"""Create label-free summaries from Inspect evaluation logs."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Any

from inspect_ai.log import EvalLog, list_eval_logs, read_eval_log


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, int | float | bool) else None


def summarize_logs(logs: Sequence[EvalLog]) -> dict[str, Any]:
    """Aggregate scorer values by source, system, and task without labels."""

    groups: dict[tuple[str, str, str], list[dict[str, float]]] = defaultdict(list)
    errors = 0
    samples_seen = 0
    for log in logs:
        for sample in log.samples or []:
            samples_seen += 1
            if sample.error is not None:
                errors += 1
            score = (sample.scores or {}).get("root_cause_scorer")
            if score is None or not isinstance(score.value, Mapping):
                continue
            values = {
                str(key): numeric
                for key, value in score.value.items()
                if (numeric := _number(value)) is not None
            }
            usage = list(sample.model_usage.values())
            values["total_tokens"] = float(sum(item.total_tokens for item in usage))
            costs = [item.total_cost for item in usage if item.total_cost is not None]
            if costs:
                values["cost_usd"] = sum(costs)
            if sample.total_time is not None:
                values["total_time_s"] = sample.total_time
            group = (
                str(sample.metadata.get("source_kind", "unknown")),
                str(sample.metadata.get("system", "unknown")),
                str(sample.metadata.get("task_index", "unknown")),
            )
            groups[group].append(values)

    rows: list[dict[str, Any]] = []
    for (source, system, task_index), scores in sorted(groups.items()):
        row: dict[str, Any] = {
            "source_kind": source,
            "system": system,
            "task_index": task_index,
            "samples": len(scores),
        }
        for metric in ("overall", "strict", "format_valid", "count_match"):
            observed = [score[metric] for score in scores if metric in score]
            row[metric] = fmean(observed) if observed else None
        for metric, output_name in (
            ("total_tokens", "mean_total_tokens"),
            ("cost_usd", "mean_cost_usd"),
            ("total_time_s", "mean_total_time_s"),
        ):
            observed = [score[metric] for score in scores if metric in score]
            row[output_name] = fmean(observed) if observed else None
        rows.append(row)
    return {
        "runs": len(logs),
        "samples": samples_seen,
        "sample_errors": errors,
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
        "| Source | System | Task | n | Overall | Strict | Format | Count | "
        "Tokens | Cost USD | Seconds |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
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
            f"| {row['source_kind']} | {row['system']} | {row['task_index']} | "
            f"{row['samples']} | {' | '.join(metrics)} | "
            f"{row['mean_total_tokens']:.0f} | {cost} | {seconds} |"
        )
    lines.extend(
        [
            "",
            "> Synthetic contract-fixture scores validate plumbing only; they are not model",
            "> performance claims on OpenRCA.",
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
