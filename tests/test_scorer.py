from __future__ import annotations

import itertools
import re
from datetime import datetime

import pytest

from inspect_rca_eval.models import BenchmarkTarget, RootCause
from inspect_rca_eval.scorer import score_prediction


def _target() -> BenchmarkTarget:
    return BenchmarkTarget(
        root_causes=[
            RootCause(
                occurrence_time="2021-03-04 18:09:00",
                component="Redis02",
                reason="high memory usage",
            )
        ],
        requested_fields=["time", "component", "reason"],
    )


def _answer(time: str = "2021-03-04 18:09:00", component: str = "Redis02") -> str:
    return (
        '{"1":{"root cause occurrence datetime":"'
        + time
        + '","root cause component":"'
        + component
        + '","root cause reason":"high memory usage"}}'
    )


def test_exact_answer_scores_all_dimensions() -> None:
    result = score_prediction(_answer(), _target())
    assert result.values == {
        "overall": 1.0,
        "strict": 1.0,
        "format_valid": 1.0,
        "count_match": 1.0,
        "time": 1.0,
        "component": 1.0,
        "reason": 1.0,
    }


@pytest.mark.parametrize(
    ("time", "expected"),
    [("2021-03-04 18:08:00", 1.0), ("2021-03-04 18:07:59", 2 / 3)],
)
def test_time_boundary_matches_upstream(time: str, expected: float) -> None:
    assert score_prediction(_answer(time=time), _target()).values["overall"] == expected


def test_partial_wrong_count_and_format_failures_are_separate() -> None:
    partial = score_prediction(_answer(component="Redis01"), _target())
    assert partial.values["overall"] == 2 / 3
    assert partial.values["strict"] == 0
    assert partial.values["format_valid"] == 1

    wrong_count = score_prediction(
        "{" + _answer()[1:-1] + "," + _answer()[1:-1].replace('"1"', '"2"') + "}",
        _target(),
    )
    assert wrong_count.values["format_valid"] == 1
    assert wrong_count.values["count_match"] == 0
    assert wrong_count.values["overall"] == 0

    malformed = score_prediction("not JSON", _target())
    assert malformed.values["overall"] == 0
    assert malformed.values["format_valid"] == 0


def test_multi_cause_matching_is_order_invariant() -> None:
    target = BenchmarkTarget(
        root_causes=[
            RootCause(component="api-1", reason="cpu"),
            RootCause(component="db-1", reason="disk"),
        ],
        requested_fields=["component", "reason"],
    )
    answer = (
        '{"1":{"root cause component":"db-1","root cause reason":"disk"},'
        '"2":{"root cause component":"api-1","root cause reason":"cpu"}}'
    )
    assert score_prediction(answer, target).values["overall"] == 1.0


def _upstream_reference(prediction: str, scoring_points: str) -> float:
    """Independent transcription of microsoft/OpenRCA main/evaluate.py."""

    pattern = (
        r'{\s*(?:"root cause occurrence datetime":\s*"(.*?)")?,?\s*'
        r'(?:"root cause component":\s*"(.*?)")?,?\s*'
        r'(?:"root cause reason":\s*"(.*?)")?\s*}'
    )
    predictions = re.findall(pattern, prediction)
    components = re.findall(
        r"The (?:\d+-th|only) predicted root cause component is ([^\n]+)", scoring_points
    )
    reasons = re.findall(
        r"The (?:\d+-th|only) predicted root cause reason is ([^\n]+)", scoring_points
    )
    times = re.findall(
        r"The (?:\d+-th|only) root cause occurrence time is within 1 minutes "
        r"\(i.e., <=1min\) of ([^\n]+)",
        scoring_points,
    )
    count = max(len(components), len(reasons), len(times))
    best = 0
    if len(predictions) == count:
        for permutation in itertools.permutations(predictions):
            points = 0
            for index in range(count):
                if components and permutation[index][1] == components[index]:
                    points += 1
                if reasons and permutation[index][2] == reasons[index]:
                    points += 1
                if times:
                    expected = datetime.strptime(times[index], "%Y-%m-%d %H:%M:%S")
                    actual = datetime.strptime(permutation[index][0], "%Y-%m-%d %H:%M:%S")
                    points += abs((expected - actual).total_seconds()) <= 60
            best = max(best, points)
    return best / (len(components) + len(reasons) + len(times))


@pytest.mark.parametrize(
    "answer",
    [
        _answer(),
        _answer(time="2021-03-04 18:08:00"),
        _answer(time="2021-03-04 18:07:59", component="Redis01"),
    ],
)
def test_parity_with_upstream_reference(answer: str) -> None:
    criteria = (
        "The only root cause occurrence time is within 1 minutes (i.e., <=1min) "
        "of 2021-03-04 18:09:00\n"
        "The only predicted root cause component is Redis02\n"
        "The only predicted root cause reason is high memory usage\n"
    )
    assert score_prediction(answer, _target()).values["overall"] == _upstream_reference(
        answer, criteria
    )
