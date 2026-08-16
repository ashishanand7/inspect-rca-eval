"""Dataset adapters for contract fixtures and the public OpenRCA corpus."""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from inspect_ai.dataset import Dataset, MemoryDataset, Sample

from inspect_rca_eval.models import BenchmarkTarget, RequestedField, RootCause, serialize_target
from inspect_rca_eval.provenance import (
    OPENRCA_REVISION,
    combine_sha256,
    sha256_file_manifest,
    sha256_files,
)

FIXTURE_ROOT = Path(__file__).parent / "fixtures"
TIMEZONE = "Asia/Shanghai"

_COMPONENT_PATTERN = re.compile(
    r"The (?:\d+-th|only) predicted root cause component is ([^\n]+)"
)
_REASON_PATTERN = re.compile(r"The (?:\d+-th|only) predicted root cause reason is ([^\n]+)")
_TIME_PATTERN = re.compile(
    r"The (?:\d+-th|only) root cause occurrence time is within 1 minutes "
    r"\(i\.e\., <=1min\) of ([^\n]+)"
)
_WINDOW_PATTERN = re.compile(
    r"(20\d\d-\d\d-\d\d \d\d:\d\d:\d\d)\s+(?:to|and|through|-)\s+"
    r"(20\d\d-\d\d-\d\d \d\d:\d\d:\d\d)",
    flags=re.I,
)


class DatasetContractError(ValueError):
    """Raised when source data cannot satisfy the benchmark contract."""


def target_from_scoring_points(scoring_points: str) -> BenchmarkTarget:
    """Convert the official OpenRCA criteria string into private typed labels."""

    components = [value.strip() for value in _COMPONENT_PATTERN.findall(scoring_points)]
    reasons = [value.strip() for value in _REASON_PATTERN.findall(scoring_points)]
    times = [value.strip() for value in _TIME_PATTERN.findall(scoring_points)]
    count = max((len(components), len(reasons), len(times)), default=0)
    if count == 0:
        raise DatasetContractError("scoring_points contains no recognized OpenRCA criteria")
    for name, values in (("component", components), ("reason", reasons), ("time", times)):
        if values and len(values) != count:
            raise DatasetContractError(f"{name} criteria count does not match other fields")

    requested_fields: list[RequestedField] = []
    if times:
        requested_fields.append("time")
    if components:
        requested_fields.append("component")
    if reasons:
        requested_fields.append("reason")

    root_causes = [
        RootCause(
            occurrence_time=times[index] if times else None,
            component=components[index] if components else None,
            reason=reasons[index] if reasons else None,
        )
        for index in range(count)
    ]
    return BenchmarkTarget(root_causes=root_causes, requested_fields=requested_fields)


def _fixture_files(manifest: Path) -> list[Path]:
    files = [manifest]
    with manifest.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            telemetry_dir = manifest.parent / record["telemetry_path"]
            files.extend(path for path in telemetry_dir.rglob("*.csv") if path.is_file())
    return files


def load_fixture_dataset(manifest_path: str | Path | None = None) -> Dataset:
    """Load small synthetic cases that exercise the same I/O and score contract.

    These cases are for deterministic tests and demonstrations, not for reporting
    scientific model performance.
    """

    manifest = Path(manifest_path) if manifest_path else FIXTURE_ROOT / "manifest.jsonl"
    manifest = manifest.resolve()
    if not manifest.is_file():
        raise DatasetContractError(f"fixture manifest not found: {manifest}")

    fingerprint = sha256_files(_fixture_files(manifest), base=manifest.parent)
    samples: list[Sample] = []
    seen_ids: set[str] = set()
    with manifest.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            record: dict[str, Any] = json.loads(line)
            sample_id = str(record["id"])
            if sample_id in seen_ids:
                raise DatasetContractError(f"duplicate fixture id: {sample_id}")
            seen_ids.add(sample_id)
            telemetry_dir = (manifest.parent / record["telemetry_path"]).resolve()
            if manifest.parent not in telemetry_dir.parents or not telemetry_dir.is_dir():
                raise DatasetContractError(
                    f"line {line_number}: invalid telemetry path {telemetry_dir}"
                )
            target = BenchmarkTarget.model_validate(record["target"])
            metadata = {
                "case_id": sample_id,
                "system": record["system"],
                "task_index": record["task_index"],
                "requested_fields": target.requested_fields,
                "telemetry_dir": str(telemetry_dir),
                "window_start": record["window_start"],
                "window_end": record["window_end"],
                "timezone": record.get("timezone", TIMEZONE),
                "source_kind": "synthetic-contract-fixture",
                "dataset_sha256": fingerprint,
                "fingerprint_scope": "fixture manifest and referenced CSV contents",
            }
            samples.append(
                Sample(
                    id=sample_id,
                    input=record["instruction"],
                    target=serialize_target(target),
                    metadata=metadata,
                )
            )
    if not samples:
        raise DatasetContractError("fixture manifest contains no samples")
    return MemoryDataset(samples=samples, name="openrca-contract-fixtures")


def _resolve_system_dir(root: Path, system: str) -> Path:
    candidates = [root / system, root / "dataset" / system]
    for candidate in candidates:
        if (candidate / "query.csv").is_file() and (candidate / "record.csv").is_file():
            return candidate.resolve()
    raise DatasetContractError(
        f"could not find query.csv and record.csv for {system!r} under {root}"
    )


def parse_sample_indices(
    value: str | int | Sequence[str | int] | None,
) -> list[int] | None:
    """Parse zero-based source rows from CLI scalar, string, or list values."""

    if value is None:
        return None
    if isinstance(value, int):
        indices = [value]
    elif isinstance(value, str):
        parts = [part.strip() for part in value.split(",") if part.strip()]
        if not parts:
            raise DatasetContractError("sample_indices must contain at least one row index")
        try:
            indices = [int(part) for part in parts]
        except ValueError as exc:
            raise DatasetContractError(
                "sample_indices must be comma-separated integers"
            ) from exc
    else:
        if not value:
            raise DatasetContractError("sample_indices must contain at least one row index")
        indices = []
        for index in value:
            if isinstance(index, bool) or not isinstance(index, str | int):
                raise DatasetContractError("sample_indices must contain only integers")
            try:
                indices.append(int(index))
            except ValueError as exc:
                raise DatasetContractError(
                    "sample_indices must contain only integers"
                ) from exc
    if any(index < 0 for index in indices):
        raise DatasetContractError("sample_indices cannot contain negative values")
    if len(indices) != len(set(indices)):
        raise DatasetContractError("sample_indices cannot contain duplicates")
    return indices


def _window(instruction: str, timestamp: float) -> tuple[str, str]:
    match = _WINDOW_PATTERN.search(instruction)
    if match:
        return match.group(1), match.group(2)
    event = datetime.fromtimestamp(timestamp, ZoneInfo(TIMEZONE))
    start = event.replace(minute=event.minute - event.minute % 30, second=0, microsecond=0)
    return (
        start.strftime("%Y-%m-%d %H:%M:%S"),
        (start + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S"),
    )


def load_openrca_dataset(
    data_root: str | Path,
    system: str = "Bank",
    limit: int | None = None,
    sample_indices: Sequence[int] | None = None,
) -> Dataset:
    """Adapt an on-disk OpenRCA system directory into Inspect samples.

    ``record.csv`` is used only at load time to resolve the telemetry date. Its
    labels are never placed in sample metadata or exposed through agent tools.
    """

    root = Path(data_root).expanduser().resolve()
    system_dir = _resolve_system_dir(root, system)
    query_path = system_dir / "query.csv"
    record_path = system_dir / "record.csv"
    with query_path.open(encoding="utf-8", newline="") as handle:
        queries = list(csv.DictReader(handle))
    with record_path.open(encoding="utf-8", newline="") as handle:
        records = list(csv.DictReader(handle))
    if len(queries) != len(records):
        raise DatasetContractError("query.csv and record.csv row counts differ")
    indexed_rows = [
        (index, query, record)
        for index, (query, record) in enumerate(zip(queries, records, strict=True))
    ]
    if sample_indices is not None:
        if len(sample_indices) != len(set(sample_indices)):
            raise DatasetContractError("sample_indices cannot contain duplicates")
        if any(index < 0 or index >= len(indexed_rows) for index in sample_indices):
            raise DatasetContractError(
                f"sample_indices must be between 0 and {len(indexed_rows) - 1}"
            )
        indexed_rows = [indexed_rows[index] for index in sample_indices]
    if limit is not None:
        if limit < 1:
            raise DatasetContractError("limit must be positive")
        indexed_rows = indexed_rows[:limit]
    if not indexed_rows:
        raise DatasetContractError("OpenRCA selection contains no samples")

    index_fingerprint = sha256_files([query_path, record_path], base=system_dir)
    selected_indices = [source_index for source_index, _, _ in indexed_rows]
    selection_fingerprint = combine_sha256(*(str(index) for index in selected_indices))
    telemetry_dirs: set[Path] = set()
    for source_index, _, record in indexed_rows:
        try:
            timestamp = float(record["timestamp"])
        except (KeyError, TypeError, ValueError) as exc:
            raise DatasetContractError(f"invalid record row {source_index}: {exc}") from exc
        date = datetime.fromtimestamp(timestamp, ZoneInfo(TIMEZONE)).strftime("%Y_%m_%d")
        telemetry_dir = (system_dir / "telemetry" / date).resolve()
        if not telemetry_dir.is_dir():
            raise DatasetContractError(
                f"telemetry directory missing for row {source_index}: {telemetry_dir}"
            )
        telemetry_dirs.add(telemetry_dir)
    telemetry_files = {
        path
        for directory in telemetry_dirs
        for path in directory.rglob("*.csv")
        if path.is_file()
    }
    telemetry_fingerprint = sha256_file_manifest(telemetry_files, base=system_dir)
    fingerprint = combine_sha256(
        index_fingerprint,
        selection_fingerprint,
        telemetry_fingerprint,
    )
    samples: list[Sample] = []
    for source_index, query, record in indexed_rows:
        try:
            timestamp = float(record["timestamp"])
            instruction = query["instruction"]
            target = target_from_scoring_points(query["scoring_points"])
        except (KeyError, TypeError, ValueError) as exc:
            raise DatasetContractError(f"invalid source row {source_index}: {exc}") from exc
        date = datetime.fromtimestamp(timestamp, ZoneInfo(TIMEZONE)).strftime("%Y_%m_%d")
        telemetry_dir = (system_dir / "telemetry" / date).resolve()
        if not telemetry_dir.is_dir():
            raise DatasetContractError(
                f"telemetry directory missing for row {source_index}: {telemetry_dir}"
            )
        window_start, window_end = _window(instruction, timestamp)
        sample_id = f"{system}:{source_index:04d}"
        samples.append(
            Sample(
                id=sample_id,
                input=instruction,
                target=serialize_target(target),
                metadata={
                    "case_id": sample_id,
                    "system": system,
                    "task_index": query["task_index"],
                    "requested_fields": target.requested_fields,
                    "telemetry_dir": str(telemetry_dir),
                    "window_start": window_start,
                    "window_end": window_end,
                    "timezone": TIMEZONE,
                    "source_kind": "openrca",
                    "source_row_index": source_index,
                    "dataset_sha256": fingerprint,
                    "dataset_index_sha256": index_fingerprint,
                    "selection_sha256": selection_fingerprint,
                    "telemetry_manifest_sha256": telemetry_fingerprint,
                    "fingerprint_scope": (
                        "query/record contents, selected source rows, and telemetry "
                        "relative paths and byte sizes"
                    ),
                    "upstream_revision": OPENRCA_REVISION,
                },
            )
        )
    return MemoryDataset(samples=samples, name=f"openrca-{system.lower().replace('/', '-')}")
