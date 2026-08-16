from __future__ import annotations

import pytest

from inspect_rca_eval.study import StudyRecord, _paired_effects, _repeat_stability


def _record(
    *,
    evidence: str,
    epoch: int,
    model: str,
    sample_id: str,
    overall: float,
    prediction: str,
) -> StudyRecord:
    scores = {
        "overall": overall,
        "strict": float(overall == 1.0),
        "format_valid": 1.0,
        "count_match": 1.0,
        "time": overall,
        "component": None,
        "reason": None,
    }
    return StudyRecord(
        experiment=f"study-{evidence}-e{epoch}",
        epoch=epoch,
        evidence=evidence,
        model=model,
        model_id=model.lower(),
        sample_id=sample_id,
        source_row_index=int(sample_id),
        requested_fields=("time",),
        target='{"1":{"root cause occurrence datetime":"t"}}',
        completion=prediction,
        semantic_prediction=prediction,
        scores=scores,
        final_attempt_tokens=10,
        estimated_final_attempt_cost_usd=0.01,
        total_time_s=1.0,
        error=False,
        limit=False,
    )


def test_paired_effects_match_model_case_and_epoch() -> None:
    records = [
        _record(evidence="all", epoch=1, model="A", sample_id="1", overall=0.0, prediction="x"),
        _record(evidence="metrics", epoch=1, model="A", sample_id="1", overall=1.0, prediction="y"),
        _record(evidence="all", epoch=1, model="A", sample_id="2", overall=0.5, prediction="z"),
        _record(evidence="metrics", epoch=1, model="A", sample_id="2", overall=0.0, prediction="q"),
    ]

    effect = _paired_effects(records)[0]

    assert effect["pairs"] == 2
    assert effect["mean_overall_delta"] == 0.25
    assert effect["case_cluster_stderr"] == pytest.approx(0.75)
    assert (effect["wins"], effect["ties"], effect["losses"]) == (1, 0, 1)


def test_repeat_stability_uses_semantic_answers_and_case_clusters() -> None:
    records = [
        _record(evidence="all", epoch=1, model="A", sample_id="1", overall=0.0, prediction="x"),
        _record(evidence="all", epoch=2, model="A", sample_id="1", overall=1.0, prediction="x"),
        _record(evidence="all", epoch=1, model="A", sample_id="2", overall=0.5, prediction="y"),
        _record(evidence="all", epoch=2, model="A", sample_id="2", overall=0.5, prediction="z"),
    ]

    result = _repeat_stability(records)[0]

    assert result["all_epochs_same_prediction_cases"] == 1
    assert result["pairwise_semantic_agreement"] == 0.5
    assert result["aggregate"]["overall"]["mean"] == 0.5
    assert result["aggregate"]["overall"]["case_cluster_stderr"] == 0.0
