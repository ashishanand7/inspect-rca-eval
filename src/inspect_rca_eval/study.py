"""Analyze a frozen multi-model OpenRCA study across evidence conditions and epochs."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from statistics import fmean, stdev
from typing import Any

from inspect_ai.log import EvalLog, list_eval_logs, read_eval_log

from inspect_rca_eval.models import deserialize_target, parse_prediction
from inspect_rca_eval.report import summarize_logs

_SCORES = ("overall", "strict", "format_valid", "count_match", "time", "component", "reason")
_MODEL_NAMES = {
    "gpt-5.6-luna": "Luna",
    "qwen3.7-flash": "Qwen",
    "deepseek-v4-flash-0731": "DeepSeek",
    "muse-spark-1.2": "Muse",
    "minimax-m3": "MiniMax",
}


@dataclass(frozen=True)
class StudyRecord:
    """One retained final sample attempt in the frozen study."""

    experiment: str
    epoch: int
    evidence: str
    model: str
    model_id: str
    sample_id: str
    source_row_index: int
    requested_fields: tuple[str, ...]
    target: str
    completion: str
    semantic_prediction: str | None
    scores: dict[str, float | None]
    final_attempt_tokens: int
    estimated_final_attempt_cost_usd: float | None
    total_time_s: float | None
    error: bool
    limit: bool


def _finite(value: object) -> float | None:
    if not isinstance(value, int | float | bool):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _mean(values: Sequence[float]) -> float | None:
    return fmean(values) if values else None


def _stderr(values: Sequence[float]) -> float | None:
    return stdev(values) / math.sqrt(len(values)) if len(values) > 1 else None


def _model_name(model_id: str) -> str:
    slug = model_id.rsplit("/", maxsplit=1)[-1]
    return _MODEL_NAMES.get(slug, slug)


def _epoch(experiment: str) -> int:
    match = re.search(r"-e(\d+)$", experiment)
    if match is None:
        raise ValueError(f"experiment metadata has no epoch suffix: {experiment!r}")
    return int(match.group(1))


def _numbered_causes(target_json: str) -> str:
    target = deserialize_target(target_json)
    payload = {
        str(index): cause.model_dump(by_alias=True, exclude_none=True)
        for index, cause in enumerate(target.root_causes, start=1)
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _semantic_prediction(completion: str, target_json: str) -> str | None:
    target = deserialize_target(target_json)
    parsed = parse_prediction(completion, target.requested_fields)
    if not parsed.format_valid:
        return None
    payload = {
        str(index): cause.model_dump(by_alias=True, exclude_none=True)
        for index, cause in enumerate(parsed.root_causes, start=1)
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _completion_excerpt(completion: str, limit: int = 600) -> str:
    """Keep submitted answers inspectable without copying long failed trajectories."""

    return completion if len(completion) <= limit else completion[: limit - 3] + "..."


def records_from_logs(logs: Sequence[EvalLog]) -> list[StudyRecord]:
    """Extract analysis records without counting discarded attempts as outcomes."""

    records: list[StudyRecord] = []
    for log in logs:
        metadata = log.eval.metadata or {}
        experiment = str(metadata.get("experiment", ""))
        epoch = _epoch(experiment)
        evidence = str(metadata.get("evidence", "unknown"))
        model_id = str(log.eval.model)
        for sample in log.samples or []:
            sample_metadata = sample.metadata or {}
            target_json = str(sample.target)
            completion = sample.output.completion if sample.output is not None else ""
            scorer = (sample.scores or {}).get("root_cause_scorer")
            score_value = scorer.value if scorer is not None else {}
            score_mapping = score_value if isinstance(score_value, Mapping) else {}
            usage = list(sample.model_usage.values())
            costs = [item.total_cost for item in usage if item.total_cost is not None]
            records.append(
                StudyRecord(
                    experiment=experiment,
                    epoch=epoch,
                    evidence=evidence,
                    model=_model_name(model_id),
                    model_id=model_id,
                    sample_id=str(sample.id),
                    source_row_index=int(sample_metadata.get("source_row_index", -1)),
                    requested_fields=tuple(
                        str(field) for field in sample_metadata.get("requested_fields", [])
                    ),
                    target=_numbered_causes(target_json),
                    completion=_completion_excerpt(completion),
                    semantic_prediction=_semantic_prediction(completion, target_json),
                    scores={key: _finite(score_mapping.get(key)) for key in _SCORES},
                    final_attempt_tokens=sum(item.total_tokens for item in usage),
                    estimated_final_attempt_cost_usd=sum(costs) if costs else None,
                    total_time_s=sample.total_time,
                    error=sample.error is not None,
                    limit=sample.limit is not None,
                )
            )
    return records


def _clustered_metric(records: Sequence[StudyRecord], metric: str) -> dict[str, Any]:
    by_case: dict[str, list[float]] = defaultdict(list)
    observed: list[float] = []
    for record in records:
        value = record.scores.get(metric)
        if value is not None:
            observed.append(value)
            by_case[record.sample_id].append(value)
    case_means = [fmean(values) for values in by_case.values()]
    return {
        "mean": _mean(observed),
        "case_cluster_stderr": _stderr(case_means),
        "observations": len(observed),
        "cases": len(case_means),
    }


def _aggregate_records(records: Sequence[StudyRecord]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "samples": len(records),
        "cases": len({record.sample_id for record in records}),
        "models": len({record.model for record in records}),
        "epochs": len({record.epoch for record in records}),
        "errors": sum(record.error for record in records),
        "limits": sum(record.limit for record in records),
        "mean_final_attempt_tokens": _mean(
            [float(record.final_attempt_tokens) for record in records]
        ),
        "mean_seconds": _mean(
            [record.total_time_s for record in records if record.total_time_s is not None]
        ),
    }
    for metric in _SCORES:
        result[metric] = _clustered_metric(records, metric)
    return result


def _group_summary(records: Sequence[StudyRecord], key: str) -> list[dict[str, Any]]:
    groups: dict[object, list[StudyRecord]] = defaultdict(list)
    for record in records:
        groups[getattr(record, key)].append(record)
    return [
        {key: value, **_aggregate_records(group)}
        for value, group in sorted(groups.items(), key=lambda item: str(item[0]))
    ]


def _paired_effects(records: Sequence[StudyRecord]) -> list[dict[str, Any]]:
    index = {
        (record.evidence, record.epoch, record.model, record.sample_id): record
        for record in records
    }
    observed_evidence = {record.evidence for record in records}
    comparisons = [(evidence, "all") for evidence in sorted(observed_evidence - {"all"})]
    if {"metrics", "metrics-traces"}.issubset(observed_evidence):
        comparisons.append(("metrics-traces", "metrics"))
    effects: list[dict[str, Any]] = []
    for evidence, reference_evidence in comparisons:
        pairs: list[tuple[StudyRecord, StudyRecord]] = []
        for record in records:
            if record.evidence != evidence:
                continue
            reference = index.get(
                (reference_evidence, record.epoch, record.model, record.sample_id)
            )
            if reference is not None:
                pairs.append((record, reference))
        if not pairs:
            continue

        def summarize_pairs(selected: Sequence[tuple[StudyRecord, StudyRecord]]) -> dict[str, Any]:
            deltas_by_case: dict[str, list[float]] = defaultdict(list)
            deltas: list[float] = []
            for treatment, reference in selected:
                treatment_score = treatment.scores["overall"]
                reference_score = reference.scores["overall"]
                if treatment_score is None or reference_score is None:
                    continue
                delta = treatment_score - reference_score
                deltas.append(delta)
                deltas_by_case[treatment.sample_id].append(delta)
            case_deltas = {case: fmean(values) for case, values in deltas_by_case.items()}
            metric_deltas: dict[str, dict[str, Any]] = {}
            for metric in _SCORES:
                values_by_case: dict[str, list[float]] = defaultdict(list)
                values: list[float] = []
                for treatment, reference in selected:
                    treatment_score = treatment.scores[metric]
                    reference_score = reference.scores[metric]
                    if treatment_score is None or reference_score is None:
                        continue
                    delta = treatment_score - reference_score
                    values.append(delta)
                    values_by_case[treatment.sample_id].append(delta)
                clustered = [fmean(case_values) for case_values in values_by_case.values()]
                metric_deltas[metric] = {
                    "pairs": len(values),
                    "mean_delta": _mean(values),
                    "case_cluster_stderr": _stderr(clustered),
                }
            return {
                "pairs": len(deltas),
                "mean_overall_delta": _mean(deltas),
                "case_cluster_stderr": _stderr(list(case_deltas.values())),
                "wins": sum(value > 0 for value in case_deltas.values()),
                "ties": sum(value == 0 for value in case_deltas.values()),
                "losses": sum(value < 0 for value in case_deltas.values()),
                "case_deltas": dict(sorted(case_deltas.items())),
                "metric_deltas": metric_deltas,
            }

        by_model: dict[str, list[tuple[StudyRecord, StudyRecord]]] = defaultdict(list)
        for pair in pairs:
            by_model[pair[0].model].append(pair)
        effects.append(
            {
                "evidence": evidence,
                "reference": reference_evidence,
                "matching": "same epoch, model, and case",
                **summarize_pairs(pairs),
                "by_model": [
                    {"model": model, **summarize_pairs(model_pairs)}
                    for model, model_pairs in sorted(by_model.items())
                ],
            }
        )
    return effects


def _repeat_stability(records: Sequence[StudyRecord]) -> list[dict[str, Any]]:
    all_records = [record for record in records if record.evidence == "all"]
    by_model: dict[str, list[StudyRecord]] = defaultdict(list)
    for record in all_records:
        by_model[record.model].append(record)
    rows: list[dict[str, Any]] = []
    for model, model_records in sorted(by_model.items()):
        epochs = sorted({record.epoch for record in model_records})
        if len(epochs) < 2:
            continue
        epoch_means: dict[str, float] = {}
        for epoch in epochs:
            scores = [
                value
                for record in model_records
                if record.epoch == epoch
                if (value := record.scores["overall"]) is not None
            ]
            if scores:
                epoch_means[str(epoch)] = fmean(scores)
        by_case: dict[str, list[StudyRecord]] = defaultdict(list)
        for record in model_records:
            by_case[record.sample_id].append(record)
        same_predictions = 0
        stable_strict = 0
        valid_pairs = 0
        agreeing_pairs = 0
        for case_records in by_case.values():
            ordered = sorted(case_records, key=lambda record: record.epoch)
            predictions = [record.semantic_prediction for record in ordered]
            if len(ordered) == len(epochs) and all(value is not None for value in predictions):
                same_predictions += len(set(predictions)) == 1
            strict_values = [record.scores["strict"] for record in ordered]
            if len(ordered) == len(epochs):
                stable_strict += len(set(strict_values)) == 1
            for first, second in itertools.combinations(predictions, 2):
                if first is None or second is None:
                    continue
                valid_pairs += 1
                agreeing_pairs += first == second
        aggregate = _aggregate_records(model_records)
        rows.append(
            {
                "model": model,
                "epochs": epochs,
                "cases": len(by_case),
                "epoch_overall_means": epoch_means,
                "epoch_mean_stdev": (stdev(epoch_means.values()) if len(epoch_means) > 1 else None),
                "all_epochs_same_prediction_cases": same_predictions,
                "all_epochs_same_prediction_share": same_predictions / len(by_case),
                "pairwise_semantic_agreement": (
                    agreeing_pairs / valid_pairs if valid_pairs else None
                ),
                "strict_outcome_stable_cases": stable_strict,
                "strict_outcome_stable_share": stable_strict / len(by_case),
                "valid_prediction_pairs": valid_pairs,
                "aggregate": aggregate,
            }
        )
    return rows


def _shared_wrong_consensus(records: Sequence[StudyRecord]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, int, str], list[StudyRecord]] = defaultdict(list)
    models_by_condition: dict[tuple[str, int], set[str]] = defaultdict(set)
    for record in records:
        groups[(record.evidence, record.epoch, record.sample_id)].append(record)
        models_by_condition[(record.evidence, record.epoch)].add(record.model)
    rows: list[dict[str, Any]] = []
    for (evidence, epoch, sample_id), group in sorted(groups.items()):
        expected = len(models_by_condition[(evidence, epoch)])
        predictions = [record.semantic_prediction for record in group]
        strict = [record.scores["strict"] for record in group]
        if (
            len(group) == expected
            and expected > 1
            and all(prediction is not None for prediction in predictions)
            and len(set(predictions)) == 1
            and all(value == 0 for value in strict)
        ):
            rows.append(
                {
                    "evidence": evidence,
                    "epoch": epoch,
                    "sample_id": sample_id,
                    "models": expected,
                    "consensus_prediction": predictions[0],
                    "target": group[0].target,
                }
            )
    return rows


def _case_results(records: Sequence[StudyRecord]) -> list[dict[str, Any]]:
    groups: dict[str, list[StudyRecord]] = defaultdict(list)
    for record in records:
        groups[record.sample_id].append(record)
    rows: list[dict[str, Any]] = []
    for sample_id, group in sorted(groups.items()):
        evidence_groups: dict[str, list[StudyRecord]] = defaultdict(list)
        for record in group:
            evidence_groups[record.evidence].append(record)
        rows.append(
            {
                "sample_id": sample_id,
                "source_row_index": group[0].source_row_index,
                "requested_fields": list(group[0].requested_fields),
                "target": group[0].target,
                "evidence": {
                    evidence: _aggregate_records(evidence_records)
                    for evidence, evidence_records in sorted(evidence_groups.items())
                },
                "predictions": [
                    {
                        "evidence": record.evidence,
                        "epoch": record.epoch,
                        "model": record.model,
                        "completion": record.completion,
                        "semantic_prediction": record.semantic_prediction,
                        "scores": record.scores,
                    }
                    for record in sorted(
                        group,
                        key=lambda item: (item.evidence, item.epoch, item.model),
                    )
                ],
            }
        )
    return rows


def _baseline_comparison(
    records: Sequence[StudyRecord], baseline: Mapping[str, Any]
) -> dict[str, Any]:
    baseline_rows = {
        str(row["sample_id"]): row
        for row in baseline.get("rows", [])
        if isinstance(row, Mapping) and "sample_id" in row
    }
    all_records = [record for record in records if record.evidence == "all"]

    def compare(selected: Sequence[StudyRecord]) -> dict[str, Any]:
        scores_by_case: dict[str, list[float]] = defaultdict(list)
        for record in selected:
            value = record.scores["overall"]
            if value is not None:
                scores_by_case[record.sample_id].append(value)
        deltas: dict[str, float] = {}
        for sample_id, values in scores_by_case.items():
            baseline_row = baseline_rows.get(sample_id)
            if baseline_row is None:
                continue
            baseline_score = _finite(baseline_row.get("overall"))
            if baseline_score is not None:
                deltas[sample_id] = fmean(values) - baseline_score
        return {
            "cases": len(deltas),
            "mean_paired_delta": _mean(list(deltas.values())),
            "paired_stderr": _stderr(list(deltas.values())),
            "wins": sum(value > 0 for value in deltas.values()),
            "ties": sum(value == 0 for value in deltas.values()),
            "losses": sum(value < 0 for value in deltas.values()),
            "case_deltas": dict(sorted(deltas.items())),
        }

    by_model: dict[str, list[StudyRecord]] = defaultdict(list)
    for record in all_records:
        by_model[record.model].append(record)
    return {
        "baseline": {
            key: baseline.get(key)
            for key in ("method", "samples", "overall", "overall_stderr", "strict")
        },
        "label_prior_diagnostics": baseline.get("label_prior_diagnostics"),
        "all_evidence": compare(all_records),
        "by_model": [
            {"model": model, **compare(model_records)}
            for model, model_records in sorted(by_model.items())
        ],
    }


def _provenance(logs: Sequence[EvalLog]) -> dict[str, Any]:
    fields = (
        "dataset_sha256",
        "implementation_revision",
        "uv_lock_sha256",
        "openrca_revision",
        "prompt_version",
        "scorer_version",
    )
    result: dict[str, Any] = {}
    for field in fields:
        values = {json.dumps((log.eval.metadata or {}).get(field), sort_keys=True) for log in logs}
        if len(values) != 1:
            raise ValueError(f"study logs disagree on frozen provenance field {field!r}")
        value = json.loads(next(iter(values)))
        if field == "dataset_sha256" and isinstance(value, list) and len(value) == 1:
            value = value[0]
        result[field] = value
    selection_values = {
        str((sample.metadata or {}).get("selection_sha256"))
        for log in logs
        for sample in log.samples or []
    }
    if len(selection_values) != 1:
        raise ValueError("study samples disagree on selection_sha256")
    result["selection_sha256"] = next(iter(selection_values))
    return result


def _run_resources(logs: Sequence[EvalLog]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for log in logs:
        metadata = log.eval.metadata or {}
        usage = list(log.stats.model_usage.values()) if log.stats is not None else []
        wall_time: float | None = None
        if log.stats is not None and log.stats.started_at and log.stats.completed_at:
            wall_time = (
                datetime.fromisoformat(log.stats.completed_at)
                - datetime.fromisoformat(log.stats.started_at)
            ).total_seconds()
        costs = [item.total_cost for item in usage if item.total_cost is not None]
        rows.append(
            {
                "experiment": str(metadata.get("experiment", "")),
                "evidence": str(metadata.get("evidence", "unknown")),
                "epoch": _epoch(str(metadata.get("experiment", ""))),
                "model": _model_name(str(log.eval.model)),
                "status": str(log.status),
                "total_tokens": sum(item.total_tokens for item in usage),
                "estimated_cost_usd": sum(costs) if costs else None,
                "wall_time_s": wall_time,
            }
        )
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["evidence"]), int(row["epoch"]))].append(row)
    by_evidence_epoch = []
    for (evidence, epoch), group in sorted(grouped.items()):
        costs = [
            float(row["estimated_cost_usd"])
            for row in group
            if row["estimated_cost_usd"] is not None
        ]
        wall_times = [
            float(row["wall_time_s"]) for row in group if row["wall_time_s"] is not None
        ]
        by_evidence_epoch.append(
            {
                "evidence": evidence,
                "epoch": epoch,
                "runs": len(group),
                "total_tokens": sum(int(row["total_tokens"]) for row in group),
                "estimated_cost_usd": sum(costs) if costs else None,
                "cumulative_model_run_wall_time_s": sum(wall_times) if wall_times else None,
            }
        )
    return {
        "runs": rows,
        "by_evidence_epoch": by_evidence_epoch,
        "total_tokens": sum(row["total_tokens"] for row in rows),
        "estimated_cost_usd": sum(
            row["estimated_cost_usd"] for row in rows if row["estimated_cost_usd"] is not None
        ),
        "cumulative_model_run_wall_time_s": sum(
            row["wall_time_s"] for row in rows if row["wall_time_s"] is not None
        ),
    }


def analyze_study(
    logs: Sequence[EvalLog], baseline: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Build the machine-readable analysis used by the walkthrough and report."""

    records = records_from_logs(logs)
    condition_groups: dict[tuple[str, int], list[StudyRecord]] = defaultdict(list)
    for record in records:
        condition_groups[(record.evidence, record.epoch)].append(record)
    condition_epochs = []
    for (evidence, epoch), group in sorted(condition_groups.items()):
        condition_epochs.append(
            {
                "evidence": evidence,
                "epoch": epoch,
                **_aggregate_records(group),
                "by_model": _group_summary(group, "model"),
            }
        )
    all_records = [record for record in records if record.evidence == "all"]
    reliability = summarize_logs(logs)
    for row in reliability["conditions"]:
        row["model_name"] = _model_name(str(row["model"]))
    provenance = _provenance(logs)
    provenance["analysis_module_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result: dict[str, Any] = {
        "scope": {
            "runs": len(logs),
            "samples": len(records),
            "models": sorted({record.model for record in records}),
            "evidence_conditions": sorted({record.evidence for record in records}),
            "epochs": sorted({record.epoch for record in records}),
            "cases": sorted({record.sample_id for record in records}),
        },
        "provenance": provenance,
        "condition_epochs": condition_epochs,
        "all_evidence_repeated": {
            "aggregate": _aggregate_records(all_records),
            "by_model": _group_summary(all_records, "model"),
        },
        "paired_evidence_effects": _paired_effects(records),
        "repeat_stability": _repeat_stability(records),
        "shared_wrong_consensus": _shared_wrong_consensus(records),
        "case_results": _case_results(records),
        "reliability": reliability,
        "resources": _run_resources(logs),
        "records": [asdict(record) for record in records],
    }
    if baseline is not None:
        result["prior_baseline_comparison"] = _baseline_comparison(records, baseline)
    return result


def _metric_cell(summary: Mapping[str, Any], metric: str) -> str:
    value = summary[metric]["mean"]
    error = summary[metric]["case_cluster_stderr"]
    if value is None:
        return "—"
    return f"{value:.3f}" if error is None else f"{value:.3f} ± {error:.3f}"


def render_markdown(analysis: Mapping[str, Any]) -> str:
    """Render the core study findings with explicit statistical qualifications."""

    scope = analysis["scope"]
    lines = [
        "# Frozen Bank study analysis",
        "",
        f"- Runs: {scope['runs']}",
        f"- Retained final samples: {scope['samples']}",
        f"- Models: {len(scope['models'])}",
        f"- Cases: {len(scope['cases'])}",
        "",
        "## Evidence conditions by epoch",
        "",
        "| Evidence | Epoch | n | Overall | Strict | Format | Tokens/sample | Seconds/sample |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in analysis["condition_epochs"]:
        lines.append(
            f"| {row['evidence']} | {row['epoch']} | {row['samples']} | "
            f"{_metric_cell(row, 'overall')} | {_metric_cell(row, 'strict')} | "
            f"{_metric_cell(row, 'format_valid')} | "
            f"{row['mean_final_attempt_tokens']:.0f} | {row['mean_seconds']:.1f} |"
        )
    lines.extend(
        [
            "",
            "> Uncertainty is standard error over case-level means, keeping repeated",
            "> runs of the same case from masquerading as independent benchmark items.",
            "",
            "## Paired evidence effects",
            "",
            "| Evidence | Reference | Pairs | Mean Δ overall | Case-cluster SE | W/T/L cases |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for row in analysis["paired_evidence_effects"]:
        lines.append(
            f"| {row['evidence']} | {row['reference']} | {row['pairs']} | "
            f"{row['mean_overall_delta']:+.3f} | {row['case_cluster_stderr']:.3f} | "
            f"{row['wins']}/{row['ties']}/{row['losses']} |"
        )
    lines.extend(
        [
            "",
            "### Requested-field diagnostics",
            "",
            "| Contrast | Field | Pairs | Mean Δ | Case-cluster SE |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for row in analysis["paired_evidence_effects"]:
        contrast = f"{row['evidence']} - {row['reference']}"
        for metric in ("time", "component", "reason"):
            effect = row["metric_deltas"][metric]
            mean_delta = effect["mean_delta"]
            stderr = effect["case_cluster_stderr"]
            mean_cell = "—" if mean_delta is None else f"{mean_delta:+.3f}"
            stderr_cell = "—" if stderr is None else f"{stderr:.3f}"
            lines.append(
                f"| {contrast} | {metric} | {effect['pairs']} | "
                f"{mean_cell} | {stderr_cell} |"
            )
    lines.extend(
        [
            "",
            "> Field rows include only cases that request that field; their denominators",
            "> therefore differ from the 50-pair overall comparison.",
        ]
    )
    for row in analysis["paired_evidence_effects"]:
        deltas = ", ".join(
            f"{case.replace('Bank:', '#')} {value:+.3f}"
            for case, value in row["case_deltas"].items()
            if value != 0
        )
        lines.extend(
            [
                "",
                f"Non-zero case contributions for `{row['evidence']} - "
                f"{row['reference']}`: {deltas or 'none'}.",
            ]
        )
    baseline = analysis.get("prior_baseline_comparison")
    if baseline is not None:
        comparison = baseline["all_evidence"]
        lines.extend(
            [
                "",
                "## Telemetry-free prior calibration",
                "",
                f"Prior overall: {baseline['baseline']['overall']:.3f}. All-evidence "
                f"paired delta: {comparison['mean_paired_delta']:+.3f} ± "
                f"{comparison['paired_stderr']:.3f} SE across cases "
                f"({comparison['wins']}/{comparison['ties']}/{comparison['losses']} W/T/L).",
                "",
                "> This baseline reads other benchmark labels and no telemetry. It is a",
                "> transductive calibration floor, not an RCA system.",
            ]
        )
    stability = analysis["repeat_stability"]
    if stability:
        lines.extend(
            [
                "",
                "## All-evidence repeat stability",
                "",
                "| Model | Overall | Epoch SD | Same answer | Pairwise agreement | Stable strict |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for row in stability:
            lines.append(
                f"| {row['model']} | {_metric_cell(row['aggregate'], 'overall')} | "
                f"{row['epoch_mean_stdev']:.3f} | "
                f"{row['all_epochs_same_prediction_cases']}/{row['cases']} | "
                f"{row['pairwise_semantic_agreement']:.1%} | "
                f"{row['strict_outcome_stable_cases']}/{row['cases']} |"
            )
        lines.extend(
            [
                "",
                "> Aggregate or strict-score stability does not imply diagnosis stability.",
                "> Semantic agreement compares canonical parsed answers across epochs.",
            ]
        )
    lines.extend(
        [
            "",
            "## Full-run resources by evidence epoch",
            "",
            "| Evidence | Epoch | Runs | Total tokens | Estimated cost USD | "
            "Cumulative model-run time |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in analysis["resources"]["by_evidence_epoch"]:
        cost = row["estimated_cost_usd"]
        wall_time = row["cumulative_model_run_wall_time_s"]
        cost_cell = "—" if cost is None else f"{cost:.4f}"
        wall_cell = "—" if wall_time is None else f"{wall_time:.0f}s"
        lines.append(
            f"| {row['evidence']} | {row['epoch']} | {row['runs']} | "
            f"{row['total_tokens']} | {cost_cell} | {wall_cell} |"
        )
    lines.extend(
        [
            "",
            "> Full-run totals include work discarded by whole-sample retries. Wall",
            "> time is summed across model runs and is not end-to-end study latency.",
        ]
    )
    lines.extend(
        [
            "",
            "## Reliability and full-run resources",
            "",
            "| Evidence | Model | Runs | n | Limits | Sample retries | Tool errors | "
            "First-submit pass | Total tokens | Estimated cost USD | Wall time |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in analysis["reliability"]["conditions"]:
        tokens = "—" if row["run_total_tokens"] is None else f"{row['run_total_tokens']:.0f}"
        cost = "—" if row["run_total_cost_usd"] is None else f"{row['run_total_cost_usd']:.4f}"
        wall = "—" if row["run_wall_time_s"] is None else f"{row['run_wall_time_s']:.0f}s"
        lines.append(
            f"| {row['evidence']} | {row['model_name']} | {row['resource_runs']} | "
            f"{row['samples']} | {row['sample_limits']} | {row['sample_retries']} | "
            f"{row['tool_errors']} | {row['first_submit_passes']}/"
            f"{row['submitted_samples']} | {tokens} | {cost} | {wall} |"
        )
    consensus = analysis["shared_wrong_consensus"]
    if consensus:
        lines.extend(
            [
                "",
                "## Cross-model shared wrong answers",
                "",
                "| Evidence | Epoch | Case | Models | Consensus | Target |",
                "|---|---:|---|---:|---|---|",
            ]
        )
        for row in consensus:
            lines.append(
                f"| {row['evidence']} | {row['epoch']} | {row['sample_id']} | "
                f"{row['models']} | `{row['consensus_prediction']}` | `{row['target']}` |"
            )
    lines.extend(
        [
            "",
            "## Reproducibility boundary",
            "",
            f"- Dataset SHA-256: `{analysis['provenance']['dataset_sha256']}`",
            f"- Selection SHA-256: `{analysis['provenance']['selection_sha256']}`",
            f"- Implementation revision: "
            f"`{analysis['provenance']['implementation_revision']}`",
            f"- Lockfile SHA-256: `{analysis['provenance']['uv_lock_sha256']}`",
            f"- Analysis module SHA-256: "
            f"`{analysis['provenance']['analysis_module_sha256']}`",
            "",
            "> Estimated costs use the checked-in rate table and may not reproduce",
            "> gateway tiering exactly. Token counts are the stronger resource measure.",
            "> Synthetic fixtures are excluded from this study; they validate contracts only.",
        ]
    )
    return "\n".join(lines) + "\n"


def _read_paths(paths: Sequence[str]) -> list[EvalLog]:
    logs: list[EvalLog] = []
    for raw_path in paths:
        path = Path(raw_path)
        if path.is_dir():
            logs.extend(read_eval_log(info) for info in list_eval_logs(str(path)))
        else:
            logs.append(read_eval_log(path))
    if not logs:
        raise ValueError("no Inspect logs found")
    if any(log.status != "success" for log in logs):
        raise ValueError("study analysis requires completed, successful eval logs")
    return logs


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="Inspect log file(s) or directories")
    parser.add_argument("--baseline", help="optional telemetry-free baseline JSON")
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    parser.add_argument("--output", help="write to this path instead of stdout")
    return parser


def main() -> None:
    """Analyze completed logs and emit JSON or Markdown."""

    args = _parser().parse_args()
    baseline = (
        json.loads(Path(args.baseline).read_text(encoding="utf-8")) if args.baseline else None
    )
    analysis = analyze_study(_read_paths(args.paths), baseline)
    content = (
        json.dumps(analysis, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.format == "json"
        else render_markdown(analysis)
    )
    if args.output:
        Path(args.output).write_text(content, encoding="utf-8")
    else:
        print(content, end="")
