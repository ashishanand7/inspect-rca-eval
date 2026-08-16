from __future__ import annotations

import pytest

from inspect_rca_eval.task import openrca_rca


def test_task_constructs_with_fixture_provenance() -> None:
    benchmark = openrca_rca()
    assert len(benchmark.dataset) == 3
    assert benchmark.version == "0.1.0"
    assert benchmark.metadata is not None
    assert benchmark.metadata["fixture_results_are_scientific_results"] is False
    assert benchmark.message_limit == 60
    assert benchmark.token_limit == 250_000


def test_real_dataset_requires_root() -> None:
    with pytest.raises(ValueError, match="data_root"):
        openrca_rca(dataset="openrca")
