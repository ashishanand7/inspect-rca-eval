from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path

from inspect_ai import Task, eval
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import (
    ChatCompletionChoice,
    ChatMessage,
    ChatMessageAssistant,
    GenerateConfig,
    ModelOutput,
    get_model,
)
from inspect_ai.solver import generate
from inspect_ai.tool import ToolChoice, ToolInfo

from inspect_rca_eval.models import BenchmarkTarget, RootCause, serialize_target
from inspect_rca_eval.report import summarize_logs
from inspect_rca_eval.scorer import root_cause_scorer, score_prediction


def _mixed_output(
    messages: list[ChatMessage],
    tools: list[ToolInfo],
    tool_choice: ToolChoice,
    config: GenerateConfig,
) -> ModelOutput:
    del tools, tool_choice, config
    answer = (
        '{"1":{"root cause occurrence datetime":"2021-03-09 08:05:00"}}'
        if "time-only" in messages[-1].text
        else '{"1":{"root cause reason":"cpu saturation"}}'
    )
    return ModelOutput(
        model="mockllm",
        choices=[
            ChatCompletionChoice(
                message=ChatMessageAssistant(content=answer),
                stop_reason="stop",
            )
        ],
    )


def _mixed_samples() -> Sequence[Sample]:
    return [
        Sample(
            id="time-only",
            input="time-only",
            target=serialize_target(
                BenchmarkTarget(
                    root_causes=[RootCause(occurrence_time="2021-03-09 08:05:00")],
                    requested_fields=["time"],
                )
            ),
        ),
        Sample(
            id="reason-only",
            input="reason-only",
            target=serialize_target(
                BenchmarkTarget(
                    root_causes=[RootCause(reason="cpu saturation")],
                    requested_fields=["reason"],
                )
            ),
        ),
    ]


def test_unrequested_fields_are_nan_and_mixed_tasks_aggregate(tmp_path: Path) -> None:
    target = BenchmarkTarget(
        root_causes=[RootCause(occurrence_time="2021-03-09 08:05:00")],
        requested_fields=["time"],
    )
    result = score_prediction(
        '{"1":{"root cause occurrence datetime":"2021-03-09 08:05:00"}}',
        target,
    )
    assert result.values["time"] == 1.0
    assert math.isnan(result.values["component"])
    assert math.isnan(result.values["reason"])

    model = get_model("mockllm/model", custom_outputs=_mixed_output, memoize=False)
    logs = eval(
        Task(
            dataset=MemoryDataset(samples=list(_mixed_samples())),
            solver=generate(),
            scorer=root_cause_scorer(),
        ),
        model=model,
        display="none",
        log_dir=str(tmp_path / "logs"),
        max_samples=1,
    )

    assert logs[0].status == "success"
    assert logs[0].samples is not None
    assert len(logs[0].samples) == 2
    summary = summarize_logs(logs)
    assert len(summary["conditions"]) == 1
    condition = summary["conditions"][0]
    assert condition["overall"] == 1.0
    assert condition["time"] == 1.0
    assert condition["component"] is None
    assert condition["reason"] == 1.0
