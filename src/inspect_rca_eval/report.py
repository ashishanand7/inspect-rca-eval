"""Create label-free summaries from Inspect evaluation logs."""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Any

from inspect_ai.log import EvalLog, list_eval_logs, read_eval_log


def _number(value: object) -> float | None:
    if not isinstance(value, int | float | bool):
        return None
    numeric = float(value)
    return numeric if math.isfinite(numeric) else None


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
    errors = 0
    samples_seen = 0
    for log in logs:
        evidence = str((log.eval.metadata or {}).get("evidence", "unknown"))
        model = str(log.eval.model)
        for sample in log.samples or []:
            samples_seen += 1
            if sample.error is not None:
                errors += 1
            source = str(sample.metadata.get("source_kind", "unknown"))
            system = str(sample.metadata.get("system", "unknown"))
            task_index = str(sample.metadata.get("task_index", "unknown"))
            condition = (source, system, evidence, model)
            if sample.error is not None:
                condition_errors[condition] += 1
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
        }
        row.update(_aggregate(scores))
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
        "Component | Reason | Tokens | Total cost USD | Seconds |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary["conditions"]:
        metrics = [
            "—" if row[key] is None else f"{row[key]:.3f}"
            for key in (
                "overall",
                "strict",
                "format_valid",
                "count_match",
                "time",
                "component",
                "reason",
            )
        ]
        cost = "—" if row["total_cost_usd"] is None else f"{row['total_cost_usd']:.4f}"
        seconds = (
            "—" if row["mean_total_time_s"] is None else f"{row['mean_total_time_s']:.2f}"
        )
        lines.append(
            f"| {row['evidence']} | {row['model']} | {row['samples']} | "
            f"{row['sample_errors']} | {' | '.join(metrics)} | "
            f"{row['mean_total_tokens']:.0f} | {cost} | {seconds} |"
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
