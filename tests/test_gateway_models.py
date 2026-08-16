from __future__ import annotations

from inspect_ai.model import get_model_info

import inspect_rca_eval._registry  # noqa: F401


def test_vercel_gateway_models_are_registered_for_cost_accounting() -> None:
    qwen = get_model_info("openai/alibaba/qwen3.7-flash")
    minimax = get_model_info("openai/minimax/minimax-m3")
    deepseek = get_model_info("openai/deepseek/deepseek-v4-flash-0731")
    muse = get_model_info("openai/meta/muse-spark-1.2")
    assert qwen is not None
    assert minimax is not None
    assert deepseek is not None
    assert muse is not None
    assert qwen.context_length == 991_000
    assert qwen.output_tokens == 64_000
    assert minimax.context_length == 1_000_000
    assert deepseek.output_tokens == 384_000
    assert muse.context_length == 1_048_576
