from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from inspect_rca_eval.dataset import (
    DatasetContractError,
    load_fixture_dataset,
    load_openrca_dataset,
    parse_sample_indices,
    target_from_scoring_points,
)
from inspect_rca_eval.models import deserialize_target


def test_fixture_dataset_has_stable_ids_and_no_label_metadata() -> None:
    first = load_fixture_dataset()
    second = load_fixture_dataset()

    assert [sample.id for sample in first] == [
        "fixture:bank-memory",
        "fixture:market-latency",
        "fixture:telecom-db",
    ]
    assert [sample.id for sample in first] == [sample.id for sample in second]
    for sample in first:
        assert sample.metadata is not None
        target = deserialize_target(str(sample.target))
        serialized_metadata = json.dumps(sample.metadata, sort_keys=True)
        assert "root_causes" not in sample.metadata
        assert "scoring_points" not in sample.metadata
        for root_cause in target.root_causes:
            assert root_cause.reason is not None
            assert root_cause.component is not None
            assert root_cause.reason not in serialized_metadata
            assert root_cause.component not in serialized_metadata


def test_fixture_fingerprint_is_stable_and_complete() -> None:
    dataset = load_fixture_dataset()
    fingerprints = {sample.metadata["dataset_sha256"] for sample in dataset if sample.metadata}
    assert len(fingerprints) == 1
    assert len(fingerprints.pop()) == 64


def test_scoring_points_adapter_handles_multiple_causes() -> None:
    target = target_from_scoring_points(
        "The 1-th root cause occurrence time is within 1 minutes (i.e., <=1min) "
        "of 2021-01-01 00:00:00\n"
        "The 1-th predicted root cause component is api-1\n"
        "The 2-th root cause occurrence time is within 1 minutes (i.e., <=1min) "
        "of 2021-01-01 00:10:00\n"
        "The 2-th predicted root cause component is db-1\n"
    )
    assert target.requested_fields == ["time", "component"]
    assert [item.component for item in target.root_causes] == ["api-1", "db-1"]


def test_missing_openrca_layout_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(DatasetContractError, match="could not find"):
        load_openrca_dataset(str(tmp_path))


def test_sample_indices_parser_fails_closed() -> None:
    assert parse_sample_indices("15, 23,57") == [15, 23, 57]
    assert parse_sample_indices(15) == [15]
    assert parse_sample_indices([15, 23, 57]) == [15, 23, 57]
    assert parse_sample_indices(["15", "23", "57"]) == [15, 23, 57]
    assert parse_sample_indices(None) is None
    with pytest.raises(DatasetContractError, match="duplicates"):
        parse_sample_indices("15,15")
    with pytest.raises(DatasetContractError, match="integers"):
        parse_sample_indices("15,nope")
    with pytest.raises(DatasetContractError, match="negative"):
        parse_sample_indices(-1)
    with pytest.raises(DatasetContractError, match="duplicates"):
        parse_sample_indices([15, 15])
    with pytest.raises(DatasetContractError, match="negative"):
        parse_sample_indices([15, -1])
    with pytest.raises(DatasetContractError, match="integers"):
        parse_sample_indices(["15", "nope"])


def test_openrca_adapter_uses_record_only_for_telemetry_date(tmp_path: Path) -> None:
    system = tmp_path / "dataset" / "Bank"
    telemetry = system / "telemetry" / "2021_03_04" / "metric"
    telemetry.mkdir(parents=True)
    with (system / "query.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["task_index", "instruction", "scoring_points"])
        writer.writeheader()
        writer.writerow(
            {
                "task_index": "task_7",
                "instruction": (
                    "Investigate 2021-03-04 18:00:00 to 2021-03-04 18:30:00."
                ),
                "scoring_points": (
                    "The only root cause occurrence time is within 1 minutes "
                    "(i.e., <=1min) of 2021-03-04 18:09:00\n"
                    "The only predicted root cause component is Redis02\n"
                    "The only predicted root cause reason is high memory usage\n"
                ),
            }
        )
    with (system / "record.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["timestamp", "component", "reason"])
        writer.writeheader()
        writer.writerow(
            {"timestamp": "1614852540", "component": "Redis02", "reason": "high memory usage"}
        )
    (telemetry / "container.csv").write_text(
        "timestamp,cmdb_id,kpi_name,value\n1614852540,Redis02,memory_used_pct,97\n",
        encoding="utf-8",
    )

    dataset = load_openrca_dataset(tmp_path, limit=1)
    sample = dataset[0]
    assert sample.id == "Bank:0000"
    assert sample.metadata is not None
    assert sample.metadata["window_start"] == "2021-03-04 18:00:00"
    assert sample.metadata["fingerprint_scope"].startswith("query/record contents")
    assert "component" not in sample.metadata
    assert "reason" not in sample.metadata


def test_openrca_adapter_selects_explicit_source_rows_before_telemetry_check(
    tmp_path: Path,
) -> None:
    system = tmp_path / "Bank"
    telemetry = system / "telemetry" / "2021_03_09" / "metric"
    telemetry.mkdir(parents=True)
    fields = ["task_index", "instruction", "scoring_points"]
    with (system / "query.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for day, component in (("04", "Redis02"), ("09", "Tomcat01")):
            writer.writerow(
                {
                    "task_index": "task_3",
                    "instruction": (
                        f"Investigate 2021-03-{day} 08:00:00 to "
                        f"2021-03-{day} 08:30:00."
                    ),
                    "scoring_points": (
                        f"The only predicted root cause component is {component}\n"
                    ),
                }
            )
    with (system / "record.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["timestamp"])
        writer.writeheader()
        writer.writerow({"timestamp": "1614816300"})
        writer.writerow({"timestamp": "1615248300"})
    (telemetry / "metric.csv").write_text("timestamp,value\n1615248300,1\n", encoding="utf-8")

    dataset = load_openrca_dataset(tmp_path, sample_indices=[1])

    assert [sample.id for sample in dataset] == ["Bank:0001"]
    assert dataset[0].metadata is not None
    assert dataset[0].metadata["source_row_index"] == 1
    assert len(dataset[0].metadata["selection_sha256"]) == 64
