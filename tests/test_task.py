from __future__ import annotations

import pytest

from inspect_rca_eval.task import agent_prompt_for_system, openrca_rca


def test_task_constructs_with_fixture_provenance() -> None:
    benchmark = openrca_rca()
    assert len(benchmark.dataset) == 3
    assert benchmark.version == "0.1.0"
    assert benchmark.metadata is not None
    assert benchmark.metadata["fixture_results_are_scientific_results"] is False
    assert benchmark.message_limit == 120
    assert benchmark.token_limit == 1_000_000


def test_real_dataset_requires_root() -> None:
    with pytest.raises(ValueError, match="data_root"):
        openrca_rca(dataset="openrca")


def test_official_reason_catalog_is_system_specific() -> None:
    bank = agent_prompt_for_system("Bank")
    market = agent_prompt_for_system("Market/cloudbed-1")

    assert "network packet loss" in bank
    assert "container packet loss" not in bank
    assert "container packet loss" in market
    assert "benchmark-wide candidates, not case evidence" in bank
