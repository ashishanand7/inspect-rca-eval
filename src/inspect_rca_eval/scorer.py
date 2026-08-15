"""Deterministic scorer preserving the official OpenRCA matching semantics."""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Any

from inspect_ai.scorer import Score, Scorer, Target, mean, scorer, stderr
from inspect_ai.solver import TaskState

from inspect_rca_eval.models import (
    BenchmarkTarget,
    RequestedField,
    RootCause,
    deserialize_target,
    parse_event_time,
    parse_prediction,
)

_SCORING_FIELDS: tuple[RequestedField, ...] = ("time", "component", "reason")


@dataclass(frozen=True)
class EvaluationResult:
    """Pure scorer output used by Inspect and unit tests."""

    values: dict[str, float]
    format_valid: bool
    count_match: bool
    explanation: str
    parsed: list[RootCause]


def _matches(field: RequestedField, expected: RootCause, actual: RootCause) -> bool:
    if field == "component":
        return actual.component == expected.component
    if field == "reason":
        return actual.reason == expected.reason
    if actual.occurrence_time is None or expected.occurrence_time is None:
        return False
    try:
        difference = abs(
            (parse_event_time(actual.occurrence_time) - parse_event_time(expected.occurrence_time))
            .total_seconds()
        )
    except ValueError:
        return False
    return difference <= 60


def score_prediction(completion: str, target: BenchmarkTarget) -> EvaluationResult:
    """Score one answer, including best permutation for multi-cause incidents."""

    parsed = parse_prediction(completion, target.requested_fields)
    count_match = len(parsed.root_causes) == len(target.root_causes)
    base = {
        "overall": 0.0,
        "strict": 0.0,
        "format_valid": float(parsed.format_valid),
        "count_match": float(count_match),
    }
    base.update(
        {
            field: 0.0 if field in target.requested_fields else float("nan")
            for field in _SCORING_FIELDS
        }
    )
    if not parsed.format_valid:
        return EvaluationResult(
            base,
            False,
            False,
            f"Format failure: {parsed.error}",
            [],
        )
    if not count_match:
        return EvaluationResult(
            base,
            True,
            False,
            f"Expected {len(target.root_causes)} root cause(s), got {len(parsed.root_causes)}.",
            parsed.root_causes,
        )

    total_criteria = len(target.root_causes) * len(target.requested_fields)
    if total_criteria == 0:
        raise ValueError("target has no scoring criteria")
    best_total = -1
    best_by_field: dict[RequestedField, int] = {
        field: 0 for field in target.requested_fields
    }
    for permutation in itertools.permutations(parsed.root_causes):
        by_field = {
            field: sum(
                _matches(field, expected, actual)
                for expected, actual in zip(target.root_causes, permutation, strict=True)
            )
            for field in target.requested_fields
        }
        current_total = sum(by_field.values())
        if current_total > best_total:
            best_total = current_total
            best_by_field = by_field

    base["overall"] = best_total / total_criteria
    base["strict"] = float(best_total == total_criteria)
    for field, matched in best_by_field.items():
        base[field] = matched / len(target.root_causes)
    failed = total_criteria - best_total
    explanation = f"Matched {best_total}/{total_criteria} criteria; {failed} failed."
    return EvaluationResult(base, True, True, explanation, parsed.root_causes)


@scorer(metrics={"*": [mean(), stderr()]})
def root_cause_scorer() -> Scorer:
    """Score OpenRCA fields, strict correctness, format, and cause count."""

    async def score(state: TaskState, target: Target) -> Score:
        benchmark_target = deserialize_target(target.text)
        result = score_prediction(state.output.completion, benchmark_target)
        parsed: list[dict[str, Any]] = [
            item.model_dump(by_alias=True, exclude_none=True) for item in result.parsed
        ]
        return Score(
            value=result.values,
            answer=state.output.completion,
            explanation=result.explanation,
            metadata={
                "parsed_prediction": parsed,
                "scorer_semantics": (
                    "exact component/reason; time within 60 seconds; best permutation"
                ),
            },
        )

    return score
