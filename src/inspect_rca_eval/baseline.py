"""Evaluate a telemetry-free label-prior baseline on an OpenRCA slice."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import timedelta
from pathlib import Path
from statistics import fmean, stdev
from typing import Any

from inspect_rca_eval.dataset import (
    DatasetContractError,
    load_openrca_dataset,
    parse_sample_indices,
    target_from_scoring_points,
)
from inspect_rca_eval.models import (
    BenchmarkTarget,
    RequestedField,
    RootCause,
    deserialize_target,
    parse_event_time,
)
from inspect_rca_eval.scorer import score_prediction

_FIELDS: tuple[RequestedField, ...] = ("time", "component", "reason")
_COUNT_WORDS = {
    "a": 1,
    "an": 1,
    "single": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
}
_FAILURE_COUNT_PATTERN = re.compile(
    r"\b(a|an|single|one|two|three|four|five|\d+)(?:\s+\w+){0,2}\s+failures?\b",
    flags=re.I,
)


def _system_dir(data_root: str | Path, system: str) -> Path:
    root = Path(data_root).expanduser().resolve()
    for candidate in (root / system, root / "dataset" / system):
        if (candidate / "query.csv").is_file():
            return candidate
    raise DatasetContractError(f"query.csv for {system!r} was not found under {root}")


def _corpus_targets(data_root: str | Path, system: str) -> list[BenchmarkTarget]:
    query_path = _system_dir(data_root, system) / "query.csv"
    with query_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    try:
        return [target_from_scoring_points(row["scoring_points"]) for row in rows]
    except KeyError as exc:
        raise DatasetContractError("query.csv is missing scoring_points") from exc


def _field_value(cause: RootCause, field: RequestedField) -> str | None:
    if field == "time":
        return cause.occurrence_time
    if field == "component":
        return cause.component
    return cause.reason


def leave_one_out_mode(
    targets: Sequence[BenchmarkTarget],
    field: RequestedField,
    excluded_index: int,
) -> str:
    """Return the modal field value after excluding one corpus row."""

    values = [
        value
        for index, target in enumerate(targets)
        if index != excluded_index
        for cause in target.root_causes
        if (value := _field_value(cause, field)) is not None
    ]
    if not values:
        raise DatasetContractError(f"no {field} labels remain after leave-one-out exclusion")
    return Counter(values).most_common(1)[0][0]


def label_prior_diagnostics(
    corpus_targets: Sequence[BenchmarkTarget],
    selected_targets: Sequence[BenchmarkTarget],
    field: RequestedField,
) -> dict[str, Any]:
    """Describe how strongly the corpus mode is represented in a selected slice."""

    corpus_values = [
        value
        for target in corpus_targets
        for cause in target.root_causes
        if (value := _field_value(cause, field)) is not None
    ]
    if not corpus_values:
        raise DatasetContractError(f"no {field} labels are available for prior diagnostics")
    mode, corpus_count = Counter(corpus_values).most_common(1)[0]
    selected_values = [
        value
        for target in selected_targets
        if field in target.requested_fields
        for cause in target.root_causes
        if (value := _field_value(cause, field)) is not None
    ]
    selected_count = selected_values.count(mode)
    return {
        "modal_label": mode,
        "corpus_matches": corpus_count,
        "corpus_labels": len(corpus_values),
        "corpus_share": corpus_count / len(corpus_values),
        "selected_matches": selected_count,
        "selected_labels": len(selected_values),
        "selected_share": selected_count / len(selected_values) if selected_values else None,
    }


def parse_failure_count(instruction: str) -> int:
    """Read the query-stated number of failures without consulting its target."""

    match = _FAILURE_COUNT_PATTERN.search(instruction)
    if match is None:
        raise DatasetContractError("could not parse a failure count from the instruction")
    token = match.group(1).lower()
    count = _COUNT_WORDS.get(token, int(token) if token.isdigit() else 0)
    if count < 1:
        raise DatasetContractError("failure count must be positive")
    return count


def prior_prediction(
    target: BenchmarkTarget,
    cause_count: int,
    window_start: str,
    window_end: str,
    component: str,
    reason: str,
) -> str:
    """Create a query-shaped constant prediction without reading telemetry."""

    start = parse_event_time(window_start)
    end = parse_event_time(window_end)
    if end <= start:
        end += timedelta(days=1)
    midpoint = (start + (end - start) / 2).strftime("%Y-%m-%d %H:%M:%S")
    causes: dict[str, dict[str, str]] = {}
    for index in range(cause_count):
        cause = RootCause(
            occurrence_time=midpoint if "time" in target.requested_fields else None,
            component=component if "component" in target.requested_fields else None,
            reason=reason if "reason" in target.requested_fields else None,
        )
        causes[str(index + 1)] = cause.model_dump(by_alias=True, exclude_none=True)
    return json.dumps(causes, separators=(",", ":"))


def _mean(rows: Sequence[Mapping[str, Any]], key: str) -> float | None:
    values = [
        float(value)
        for row in rows
        if isinstance((value := row.get(key)), int | float) and math.isfinite(float(value))
    ]
    return fmean(values) if values else None


def _stderr(rows: Sequence[Mapping[str, Any]], key: str) -> float | None:
    values = [
        float(value)
        for row in rows
        if isinstance((value := row.get(key)), int | float) and math.isfinite(float(value))
    ]
    return stdev(values) / math.sqrt(len(values)) if len(values) > 1 else None


def evaluate_prior_baseline(
    data_root: str | Path,
    system: str,
    sample_indices: Sequence[int],
) -> dict[str, Any]:
    """Score leave-one-out corpus priors plus the query-window midpoint."""

    corpus_targets = _corpus_targets(data_root, system)
    samples = load_openrca_dataset(
        data_root,
        system=system,
        sample_indices=sample_indices,
    )
    rows: list[dict[str, Any]] = []
    selected_targets: list[BenchmarkTarget] = []
    for sample in samples:
        metadata = sample.metadata or {}
        source_index = int(metadata["source_row_index"])
        target = deserialize_target(str(sample.target))
        selected_targets.append(target)
        cause_count = parse_failure_count(str(sample.input))
        if cause_count != len(target.root_causes):
            raise DatasetContractError(
                f"query-stated failure count disagrees with row {source_index} target"
            )
        component = leave_one_out_mode(corpus_targets, "component", source_index)
        reason = leave_one_out_mode(corpus_targets, "reason", source_index)
        prediction = prior_prediction(
            target,
            cause_count,
            str(metadata["window_start"]),
            str(metadata["window_end"]),
            component,
            reason,
        )
        result = score_prediction(prediction, target)
        row: dict[str, Any] = {
            "sample_id": str(sample.id),
            "source_row_index": source_index,
            "task_index": str(metadata["task_index"]),
            "requested_fields": list(target.requested_fields),
            "prediction": prediction,
        }
        row.update(
            {key: value if math.isfinite(value) else None for key, value in result.values.items()}
        )
        rows.append(row)

    first_metadata = samples[0].metadata or {}
    summary: dict[str, Any] = {
        "method": (
            "No telemetry. Component and reason are leave-one-out modal labels from "
            "other rows in the same system; time is the query-window midpoint; "
            "the cause count comes from the query text."
        ),
        "system": system,
        "samples": len(rows),
        "dataset_sha256": first_metadata.get("dataset_sha256"),
        "selection_sha256": first_metadata.get("selection_sha256"),
        "label_prior_diagnostics": {
            field: label_prior_diagnostics(corpus_targets, selected_targets, field)
            for field in _FIELDS[1:]
        },
        "rows": rows,
    }
    for field in ("overall", "strict", *_FIELDS):
        summary[field] = _mean(rows, field)
        summary[f"{field}_stderr"] = _stderr(rows, field)
    return summary


def render_markdown(summary: Mapping[str, Any]) -> str:
    """Render a compact, explicitly qualified baseline report."""

    def metric(key: str, include_stderr: bool = False) -> str:
        value = summary.get(key)
        if not isinstance(value, int | float):
            return "—"
        rendered = f"{float(value):.3f}"
        error = summary.get(f"{key}_stderr")
        if include_stderr and isinstance(error, int | float):
            rendered += f" ± {float(error):.3f} SE"
        return rendered

    lines = [
        "# Telemetry-free label-prior baseline",
        "",
        str(summary["method"]),
        "",
        f"System: `{summary['system']}`  ",
        f"Samples: {summary['samples']}  ",
        f"Overall: {metric('overall', include_stderr=True)}  ",
        f"Strict: {metric('strict', include_stderr=True)}  ",
        f"Time: {metric('time')}  ",
        f"Component: {metric('component')}  ",
        f"Reason: {metric('reason')}  ",
        f"Dataset SHA-256: `{summary['dataset_sha256']}`  ",
        f"Selection SHA-256: `{summary['selection_sha256']}`",
        "",
        "## Prior concentration",
        "",
        "| Field | Modal label | Full corpus | Selected requested labels |",
        "|---|---|---:|---:|",
    ]
    for field, diagnostic in summary["label_prior_diagnostics"].items():
        lines.append(
            f"| {field} | {diagnostic['modal_label']} | "
            f"{diagnostic['corpus_matches']}/{diagnostic['corpus_labels']} "
            f"({diagnostic['corpus_share']:.1%}) | "
            f"{diagnostic['selected_matches']}/{diagnostic['selected_labels']} "
            f"({diagnostic['selected_share']:.1%}) |"
        )
    lines.extend(
        [
            "",
            "> A selected share above the corpus share makes this calibration floor easier",
            "> to beat by label guessing and exposes selection sensitivity.",
            "",
            "## Per-case scores",
            "",
            "| Sample | Task | Fields | Overall | Strict | Time | Component | Reason |",
            "|---|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in summary["rows"]:
        values = []
        for key in ("time", "component", "reason"):
            value = row[key]
            values.append("—" if value is None else f"{float(value):.3f}")
        lines.append(
            f"| {row['sample_id']} | {row['task_index']} | "
            f"{', '.join(row['requested_fields'])} | {row['overall']:.3f} | "
            f"{row['strict']:.3f} | {' | '.join(values)} |"
        )
    lines.extend(
        [
            "",
            "> This is a transductive calibration baseline: it reads labels from other",
            "> benchmark rows to estimate priors, but reads no telemetry. It is not an RCA",
            "> system and must not be described as one.",
        ]
    )
    return "\n".join(lines) + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_root", help="OpenRCA root or dataset directory")
    parser.add_argument("--system", default="Bank")
    parser.add_argument(
        "--sample-indices",
        required=True,
        help="comma-separated, zero-based query.csv rows",
    )
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    parser.add_argument("--output", help="write to a file instead of stdout")
    return parser


def main() -> None:
    """Run the telemetry-free baseline from the command line."""

    args = _parser().parse_args()
    indices = parse_sample_indices(args.sample_indices)
    if indices is None:
        raise DatasetContractError("sample_indices are required")
    summary = evaluate_prior_baseline(args.data_root, args.system, indices)
    content = (
        json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if args.format == "json"
        else render_markdown(summary)
    )
    if args.output:
        Path(args.output).write_text(content, encoding="utf-8")
    else:
        print(content, end="")
