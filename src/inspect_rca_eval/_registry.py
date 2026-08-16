"""Inspect package entry point."""

from inspect_ai.model import ModelInfo, set_model_info

from inspect_rca_eval.scorer import root_cause_scorer
from inspect_rca_eval.task import openrca_rca
from inspect_rca_eval.tools import (
    list_components,
    list_metric_series,
    query_traces,
    search_logs,
    submit_root_cause,
    summarize_metric,
)

# Vercel exposes these models through the OpenAI-compatible provider, but the
# current Inspect model database predates their gateway-qualified identifiers.
# Register capacity metadata so native token limits and project-local cost
# overrides work without pretending they are a different model family.
set_model_info(
    "openai/alibaba/qwen3.7-flash",
    ModelInfo(
        organization="Alibaba",
        model="Qwen 3.7 Flash",
        context_length=991_000,
        output_tokens=64_000,
        reasoning=True,
        reasoning_effort_default="fixed",
    ),
)
set_model_info(
    "openai/minimax/minimax-m3",
    ModelInfo(
        organization="MiniMax",
        model="MiniMax M3",
        context_length=1_000_000,
        output_tokens=1_000_000,
        reasoning=True,
        reasoning_effort_default="fixed",
    ),
)
set_model_info(
    "openai/openai/gpt-5.6-luna",
    ModelInfo(
        organization="OpenAI",
        model="GPT-5.6 Luna via Vercel",
        context_length=1_050_000,
        output_tokens=128_000,
        reasoning=True,
        reasoning_effort_default="medium",
    ),
)
set_model_info(
    "openai/deepseek/deepseek-v4-flash-0731",
    ModelInfo(
        organization="DeepSeek",
        model="DeepSeek V4 Flash 0731",
        context_length=1_000_000,
        output_tokens=384_000,
        reasoning=True,
        reasoning_effort_default="fixed",
    ),
)
set_model_info(
    "openai/meta/muse-spark-1.2",
    ModelInfo(
        organization="Meta",
        model="Muse Spark 1.2",
        context_length=1_048_576,
        output_tokens=1_048_576,
        reasoning=True,
        reasoning_effort_default="fixed",
    ),
)

__all__ = [
    "list_components",
    "list_metric_series",
    "openrca_rca",
    "query_traces",
    "root_cause_scorer",
    "search_logs",
    "submit_root_cause",
    "summarize_metric",
]
