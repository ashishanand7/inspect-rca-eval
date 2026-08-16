from __future__ import annotations

import json

import pytest

from inspect_rca_eval.baseline import (
    leave_one_out_mode,
    parse_failure_count,
    prior_prediction,
)
from inspect_rca_eval.dataset import DatasetContractError
from inspect_rca_eval.models import BenchmarkTarget, RootCause


def test_leave_one_out_mode_excludes_the_current_row() -> None:
    targets = [
        BenchmarkTarget(root_causes=[RootCause(reason="disk")], requested_fields=["reason"]),
        BenchmarkTarget(root_causes=[RootCause(reason="network")], requested_fields=["reason"]),
        BenchmarkTarget(root_causes=[RootCause(reason="network")], requested_fields=["reason"]),
    ]

    assert leave_one_out_mode(targets, "reason", excluded_index=1) == "disk"
    assert leave_one_out_mode(targets, "reason", excluded_index=0) == "network"


def test_prior_prediction_matches_requested_fields_and_window_midpoint() -> None:
    target = BenchmarkTarget(
        root_causes=[RootCause(occurrence_time="2021-03-09 08:13:00", reason="packet loss")],
        requested_fields=["time", "reason"],
    )

    prediction = json.loads(
        prior_prediction(
            target,
            1,
            "2021-03-09 08:00:00",
            "2021-03-09 08:30:00",
            component="Tomcat01",
            reason="network packet loss",
        )
    )

    assert prediction == {
        "1": {
            "root cause occurrence datetime": "2021-03-09 08:15:00",
            "root cause reason": "network packet loss",
        }
    }


@pytest.mark.parametrize(
    ("instruction", "expected"),
    [
        ("A single failure occurred during the window.", 1),
        ("There was one reported failure in the system.", 1),
        ("Two failures were detected within the time range.", 2),
        ("The system experienced 3 separate failures.", 3),
    ],
)
def test_parse_failure_count_uses_query_text(instruction: str, expected: int) -> None:
    assert parse_failure_count(instruction) == expected


def test_parse_failure_count_fails_closed() -> None:
    with pytest.raises(DatasetContractError, match="failure count"):
        parse_failure_count("Investigate this incident.")
