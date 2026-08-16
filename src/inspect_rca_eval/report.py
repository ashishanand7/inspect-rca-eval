"""Create label-free summaries from Inspect evaluation logs."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from statistics import fmean, stdev
from typing import Any

from inspect_ai.event import ModelEvent, ToolEvent
from inspect_ai.log import EvalLog, list_eval_logs, read_eval_log


def _number(value: object) -> float | None:
    if not isinstance(value, int | float | bool):
        return None
    numeric = float(value)
    return numeric if math.isfinite(numeric) else None


def _amount(value: object) -> float | None:
    """Parse finite cost metadata, which gateways commonly serialize as text."""

    if isinstance(value, str):
        try:
            numeric = float(value)
        except ValueError:
            return None
        return numeric if math.isfinite(numeric) else None
    return _number(value)


_SCORE_METRICS = (
    "overall",
    "strict",
    "format_valid",
    "count_match",
    "time",
    "component",
    "reason",
)


def _aggregate(scores: Sequence[Mapping[str, float]]) -> dict[str, float | None]:
    values: dict[str, float | None] = {}
    for metric in _SCORE_METRICS:
        observed = [score[metric] for score in scores if metric in score]
        values[metric] = fmean(observed) if observed else None
        values[f"{metric}_stderr"] = (
            stdev(observed) / math.sqrt(len(observed)) if len(observed) > 1 else None
        )
    for metric, output_name in (
        ("total_tokens", "mean_total_tokens"),
        ("cost_usd", "mean_cost_usd"),
        ("total_time_s", "mean_total_time_s"),
    ):
        observed = [score[metric] for score in scores if metric in score]
        values[output_name] = fmean(observed) if observed else None
    observed_costs = [score["cost_usd"] for score in scores if "cost_usd" in score]
    values["total_cost_usd"] = sum(observed_costs) if observed_costs else None
    return values


def summarize_logs(logs: Sequence[EvalLog]) -> dict[str, Any]:
    """Aggregate scorer values by source, system, and task without labels."""

    groups: dict[tuple[str, str, str, str], list[dict[str, float]]] = defaultdict(list)
    conditions: dict[tuple[str, str, str, str], list[dict[str, float]]] = defaultdict(list)
    condition_errors: dict[tuple[str, str, str, str], int] = defaultdict(int)
    condition_limits: dict[tuple[str, str, str, str], int] = defaultdict(int)
    condition_sample_retries: dict[tuple[str, str, str, str], int] = defaultdict(int)
    condition_http_retries: dict[tuple[str, str, str, str], int] = defaultdict(int)
    condition_model_calls: dict[tuple[str, str, str, str], int] = defaultdict(int)
    condition_tool_calls: dict[tuple[str, str, str, str], Counter[str]] = defaultdict(
        Counter
    )
    condition_tool_errors: dict[tuple[str, str, str, str], Counter[str]] = defaultdict(
        Counter
    )
    condition_submitted_samples: dict[tuple[str, str, str, str], int] = defaultdict(int)
    condition_first_submit_passes: dict[tuple[str, str, str, str], int] = defaultdict(int)
    condition_providers: dict[tuple[str, str, str, str], Counter[str]] = defaultdict(
        Counter
    )
    condition_gateway_costs: dict[tuple[str, str, str, str], list[float]] = defaultdict(
        list
    )
    condition_run_tokens: dict[tuple[str, str, str, str], int] = defaultdict(int)
    condition_run_costs: dict[tuple[str, str, str, str], float] = defaultdict(float)
    condition_run_wall_time: dict[tuple[str, str, str, str], float] = defaultdict(float)
    condition_resource_runs: dict[tuple[str, str, str, str], int] = defaultdict(int)
    errors = 0
    samples_seen = 0
    for log in logs:
        evidence = str((log.eval.metadata or {}).get("evidence", "unknown"))
        model = str(log.eval.model)
        log_samples = list(log.samples or [])
        log_conditions = {
            (
                str(sample.metadata.get("source_kind", "unknown")),
                str(sample.metadata.get("system", "unknown")),
                evidence,
                model,
            )
            for sample in log_samples
        }
        if len(log_conditions) == 1 and log.stats is not None:
            run_condition = next(iter(log_conditions))
            run_usage = list(log.stats.model_usage.values())
            condition_run_tokens[run_condition] += sum(
                item.total_tokens for item in run_usage
            )
            condition_run_costs[run_condition] += sum(
                item.total_cost for item in run_usage if item.total_cost is not None
            )
            if log.stats.started_at and log.stats.completed_at:
                started = datetime.fromisoformat(log.stats.started_at)
                completed = datetime.fromisoformat(log.stats.completed_at)
                condition_run_wall_time[run_condition] += (completed - started).total_seconds()
            condition_resource_runs[run_condition] += 1
        for sample in log_samples:
            samples_seen += 1
            if sample.error is not None:
                errors += 1
            source = str(sample.metadata.get("source_kind", "unknown"))
            system = str(sample.metadata.get("system", "unknown"))
            task_index = str(sample.metadata.get("task_index", "unknown"))
            condition = (source, system, evidence, model)
            if sample.error is not None:
                condition_errors[condition] += 1
            if sample.limit is not None:
                condition_limits[condition] += 1
            sample_retries = sample.error_retries
            condition_sample_retries[condition] += (
                sample_retries
                if isinstance(sample_retries, int)
                else len(sample_retries or [])
            )
            submitted = False
            rejected_submission = False
            for event in sample.events or []:
                if isinstance(event, ToolEvent):
                    condition_tool_calls[condition][event.function] += 1
                    tool_failed = event.error is not None or bool(event.failed)
                    if tool_failed:
                        condition_tool_errors[condition][event.function] += 1
                    if event.function == "submit":
                        rejected_submission = rejected_submission or tool_failed
                        submitted = submitted or not tool_failed
                if not isinstance(event, ModelEvent):
                    continue
                condition_model_calls[condition] += 1
                condition_http_retries[condition] += event.retries or 0
                if event.call is None or not isinstance(event.call.response, Mapping):
                    continue
                provider_metadata = event.call.response.get("provider_metadata")
                if not isinstance(provider_metadata, Mapping):
                    continue
                gateway = provider_metadata.get("gateway")
                if not isinstance(gateway, Mapping):
                    continue
                routing = gateway.get("routing")
                if isinstance(routing, Mapping):
                    provider = routing.get("finalProvider")
                    if isinstance(provider, str):
                        condition_providers[condition][provider] += 1
                gateway_cost = _amount(gateway.get("gatewayCost"))
                if gateway_cost is not None:
                    condition_gateway_costs[condition].append(gateway_cost)
            if submitted:
                condition_submitted_samples[condition] += 1
                if not rejected_submission:
                    condition_first_submit_passes[condition] += 1
            score = (sample.scores or {}).get("root_cause_scorer")
            values: dict[str, float] = {}
            if score is not None and isinstance(score.value, Mapping):
                values.update(
                    {
                        str(key): numeric
                        for key, value in score.value.items()
                        if (numeric := _number(value)) is not None
                    }
                )
            usage = list(sample.model_usage.values())
            values["total_tokens"] = float(sum(item.total_tokens for item in usage))
            costs = [item.total_cost for item in usage if item.total_cost is not None]
            if costs:
                values["cost_usd"] = sum(costs)
            if sample.total_time is not None:
                values["total_time_s"] = sample.total_time
            group = (source, system, evidence, task_index)
            groups[group].append(values)
            conditions[condition].append(values)

    rows: list[dict[str, Any]] = []
    for (source, system, evidence, task_index), scores in sorted(groups.items()):
        row: dict[str, Any] = {
            "source_kind": source,
            "system": system,
            "evidence": evidence,
            "task_index": task_index,
            "samples": len(scores),
        }
        row.update(_aggregate(scores))
        rows.append(row)

    condition_rows: list[dict[str, Any]] = []
    for (source, system, evidence, model), scores in sorted(conditions.items()):
        row = {
            "source_kind": source,
            "system": system,
            "evidence": evidence,
            "model": model,
            "samples": len(scores),
            "sample_errors": condition_errors[(source, system, evidence, model)],
            "sample_limits": condition_limits[(source, system, evidence, model)],
            "sample_retries": condition_sample_retries[
                (source, system, evidence, model)
            ],
            "http_retries": condition_http_retries[(source, system, evidence, model)],
            "model_calls": condition_model_calls[(source, system, evidence, model)],
            "tool_calls": sum(
                condition_tool_calls[(source, system, evidence, model)].values()
            ),
            "tool_usage": dict(
                sorted(condition_tool_calls[(source, system, evidence, model)].items())
            ),
            "tool_errors": sum(
                condition_tool_errors[(source, system, evidence, model)].values()
            ),
            "rejected_submissions": condition_tool_errors[
                (source, system, evidence, model)
            ]["submit"],
            "submitted_samples": condition_submitted_samples[
                (source, system, evidence, model)
            ],
            "first_submit_passes": condition_first_submit_passes[
                (source, system, evidence, model)
            ],
            "tool_error_usage": dict(
                sorted(condition_tool_errors[(source, system, evidence, model)].items())
            ),
            "providers": dict(
                sorted(condition_providers[(source, system, evidence, model)].items())
            ),
        }
        row.update(_aggregate(scores))
        row["resource_runs"] = condition_resource_runs[
            (source, system, evidence, model)
        ]
        row["run_total_tokens"] = (
            condition_run_tokens[(source, system, evidence, model)]
            if row["resource_runs"]
            else None
        )
        row["run_total_cost_usd"] = (
            condition_run_costs[(source, system, evidence, model)]
            if row["resource_runs"]
            else None
        )
        row["run_wall_time_s"] = (
            condition_run_wall_time[(source, system, evidence, model)]
            if row["resource_runs"]
            else None
        )
        gateway_costs = condition_gateway_costs[(source, system, evidence, model)]
        row["recorded_gateway_cost_usd"] = sum(gateway_costs) if gateway_costs else None
        row["gateway_cost_call_records"] = len(gateway_costs)
        condition_rows.append(row)
    return {
        "runs": len(logs),
        "samples": samples_seen,
        "sample_errors": errors,
        "conditions": condition_rows,
        "groups": rows,
    }


def render_markdown(summary: Mapping[str, Any]) -> str:
    """Render a compact review table."""

    lines = [
        "# Evaluation summary",
        "",
        f"Runs: {summary['runs']}  ",
        f"Samples: {summary['samples']}  ",
        f"Sample errors: {summary['sample_errors']}",
        "",
        "## Conditions",
        "",
        "| Evidence | Model | n | Errors | Overall | Strict | Format | Count | Time | "
        "Component | Reason | Mean final-attempt tokens | Final-attempt cost USD | "
        "Recorded gateway cost USD | Mean seconds |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary["conditions"]:
        metrics = []
        for key in (
            "overall",
            "strict",
            "format_valid",
            "count_match",
            "time",
            "component",
            "reason",
        ):
            if row[key] is None:
                metrics.append("—")
            elif key in {"overall", "strict"} and row[f"{key}_stderr"] is not None:
                metrics.append(f"{row[key]:.3f} ± {row[f'{key}_stderr']:.3f}")
            else:
                metrics.append(f"{row[key]:.3f}")
        cost = "—" if row["total_cost_usd"] is None else f"{row['total_cost_usd']:.4f}"
        if row["recorded_gateway_cost_usd"] is None:
            gateway_cost = "—"
        else:
            gateway_cost = (
                f"{row['recorded_gateway_cost_usd']:.4f} "
                f"({row['gateway_cost_call_records']}/{row['model_calls']} calls)"
            )
        seconds = (
            "—" if row["mean_total_time_s"] is None else f"{row['mean_total_time_s']:.2f}"
        )
        lines.append(
            f"| {row['evidence']} | {row['model']} | {row['samples']} | "
            f"{row['sample_errors']} | {' | '.join(metrics)} | "
            f"{row['mean_total_tokens']:.0f} | {cost} | {gateway_cost} | {seconds} |"
        )
    lines.extend(
        [
            "",
            "> Overall and strict values show mean ± standard error when n > 1.",
            "> Estimated cost uses the checked-in rate table. Recorded gateway cost",
            "> sums only raw responses retained in the Inspect log; the call fraction",
            "> makes incomplete coverage explicit.",
            "> Final-attempt token/cost columns omit work discarded by whole-sample",
            "> retries. The run-resource table includes those attempts.",
            "",
            "## Reliability and behavior",
            "",
            "| Evidence | Model | Limits | Sample retries | Retained HTTP retries | "
            "Model calls | "
            "Tool calls | Tool errors | First-submit pass | Rejected submissions | "
            "Providers in raw call records |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for row in summary["conditions"]:
        providers = ", ".join(
            f"{provider} ({count})" for provider, count in row["providers"].items()
        ) or "—"
        lines.append(
            f"| {row['evidence']} | {row['model']} | {row['sample_limits']} | "
            f"{row['sample_retries']} | {row['http_retries']} | {row['model_calls']} | "
            f"{row['tool_calls']} | {row['tool_errors']} | "
            f"{row['first_submit_passes']}/{row['submitted_samples']} | "
            f"{row['rejected_submissions']} | {providers} |"
        )
    lines.extend(
        [
            "",
            "> Event-level counts describe retained sample attempts. Inspect preserves the",
            "> number of discarded sample retries and their resource usage, but not every",
            "> intermediate tool/model event from those attempts.",
            "",
            "## Run resources",
            "",
            "| Evidence | Model | Runs | Total tokens | Estimated cost USD | Wall time |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for row in summary["conditions"]:
        run_tokens = (
            "—" if row["run_total_tokens"] is None else f"{row['run_total_tokens']:.0f}"
        )
        run_cost = (
            "—"
            if row["run_total_cost_usd"] is None
            else f"{row['run_total_cost_usd']:.4f}"
        )
        wall_time = (
            "—" if row["run_wall_time_s"] is None else f"{row['run_wall_time_s']:.0f}s"
        )
        lines.append(
            f"| {row['evidence']} | {row['model']} | {row['resource_runs']} | "
            f"{run_tokens} | {run_cost} | {wall_time} |"
        )
    lines.extend(
        [
            "",
            "## Task slices",
            "",
            "| Evidence | Source | System | Task | n | Overall | Strict | Format | Count | "
            "Tokens | Mean cost USD | Seconds |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in summary["groups"]:
        metrics = [
            "—" if row[key] is None else f"{row[key]:.3f}"
            for key in ("overall", "strict", "format_valid", "count_match")
        ]
        cost = "—" if row["mean_cost_usd"] is None else f"{row['mean_cost_usd']:.4f}"
        seconds = (
            "—" if row["mean_total_time_s"] is None else f"{row['mean_total_time_s']:.2f}"
        )
        lines.append(
            f"| {row['evidence']} | {row['source_kind']} | {row['system']} | "
            f"{row['task_index']} | "
            f"{row['samples']} | {' | '.join(metrics)} | "
            f"{row['mean_total_tokens']:.0f} | {cost} | {seconds} |"
        )
    lines.extend(
        [
            "",
            "> Synthetic contract-fixture scores validate plumbing only; they are not model",
            "> performance claims on OpenRCA.",
            "> Single-epoch real-data pilots are descriptive and should not be treated as",
            "> statistically stable model rankings.",
        ]
    )
    return "\n".join(lines) + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="Inspect log file(s) or directories")
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    parser.add_argument("--output", help="write the report to this path instead of stdout")
    return parser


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
    return logs


def main() -> None:
    """Read logs and emit JSON or Markdown."""

    args = _parser().parse_args()
    summary = summarize_logs(_read_paths(args.paths))
    content = (
        json.dumps(summary, indent=2, sort_keys=True) + "\n"
        if args.format == "json"
        else render_markdown(summary)
    )
    if args.output:
        Path(args.output).write_text(content, encoding="utf-8")
    else:
        print(content, end="")
