from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from inspect_ai import eval
from inspect_ai.event import ToolEvent
from inspect_ai.model import (
    ChatCompletionChoice,
    ChatMessage,
    ChatMessageAssistant,
    ChatMessageTool,
    GenerateConfig,
    ModelOutput,
    get_model,
)
from inspect_ai.tool import ToolCall, ToolChoice, ToolInfo

from inspect_rca_eval.report import render_markdown, summarize_logs
from inspect_rca_eval.task import openrca_rca

_CASES = {
    "Bank incident": {
        "component": "Redis02",
        "kpi": "memory_used_pct",
        "start": "2021-03-04 18:00:00",
        "end": "2021-03-04 18:30:00",
        "answer": (
            '{"1":{"root cause occurrence datetime":"2021-03-04 18:09:00",'
            '"root cause component":"Redis02","root cause reason":"high memory usage"}}'
        ),
    },
    "Market incident": {
        "component": "adservice-1",
        "kpi": "network_receive_latency_ms",
        "start": "2022-03-20 17:00:00",
        "end": "2022-03-20 17:30:00",
        "answer": (
            '{"1":{"root cause occurrence datetime":"2022-03-20 17:05:00",'
            '"root cause component":"adservice-1",'
            '"root cause reason":"container network latency"}}'
        ),
    },
    "Telecom incident": {
        "component": "db_003",
        "kpi": "active_db_connections",
        "start": "2020-04-11 10:00:00",
        "end": "2020-04-11 10:30:00",
        "answer": (
            '{"1":{"root cause occurrence datetime":"2020-04-11 10:12:00",'
            '"root cause component":"db_003","root cause reason":"db connection limit"}}'
        ),
    },
}


def _tool_output(function: str, arguments: dict[str, object], sequence: int) -> ModelOutput:
    call = ToolCall(id=f"mock-call-{sequence}", function=function, arguments=arguments)
    return ModelOutput(
        model="mockllm",
        choices=[
            ChatCompletionChoice(
                message=ChatMessageAssistant(content="", tool_calls=[call]),
                stop_reason="tool_calls",
            )
        ],
    )


def _mock_investigator(
    messages: list[ChatMessage],
    tools: list[ToolInfo],
    tool_choice: ToolChoice,
    config: GenerateConfig,
) -> ModelOutput:
    del tools, tool_choice, config
    transcript = "\n".join(message.text for message in messages)
    case = next(value for marker, value in _CASES.items() if marker in transcript)
    completed_tools = sum(isinstance(message, ChatMessageTool) for message in messages)
    common = {"start": case["start"], "end": case["end"]}
    calls: list[tuple[str, dict[str, object]]] = [
        ("list_components", {"source": "metric"}),
        ("list_metric_series", {}),
        (
            "summarize_metric",
            {**common, "component": case["component"], "kpi": case["kpi"]},
        ),
        ("query_traces", {**common, "component": case["component"], "limit": 5}),
        ("search_logs", {**common, "component": case["component"], "limit": 5}),
        ("submit", {"answer": case["answer"]}),
    ]
    function, arguments = calls[completed_tools]
    return _tool_output(function, arguments, completed_tools)


def test_inspect_react_tools_and_scorer_end_to_end(tmp_path: Path) -> None:
    model = get_model(
        "mockllm/model",
        custom_outputs=_mock_investigator,
        memoize=False,
    )
    logs = eval(
        openrca_rca(cost_limit=None),
        model=model,
        display="none",
        log_dir=str(tmp_path / "logs"),
        max_samples=1,
    )

    assert len(logs) == 1
    assert logs[0].status == "success"
    assert logs[0].samples is not None
    assert len(logs[0].samples) == 3
    for sample in logs[0].samples:
        assert sample.scores is not None
        value = sample.scores["root_cause_scorer"].value
        assert isinstance(value, Mapping)
        assert value["overall"] == 1.0
        tool_names = [
            event.function for event in sample.events if isinstance(event, ToolEvent)
        ]
        assert tool_names == [
            "list_components",
            "list_metric_series",
            "summarize_metric",
            "query_traces",
            "search_logs",
            "submit",
        ]

    summary = summarize_logs(logs)
    assert summary["samples"] == 3
    assert summary["sample_errors"] == 0
    assert len(summary["groups"]) == 3
    assert all(row["overall"] == 1.0 for row in summary["groups"])
    assert len(summary["conditions"]) == 3
    for condition in summary["conditions"]:
        assert condition["sample_limits"] == 0
        assert condition["sample_retries"] == 0
        assert condition["http_retries"] == 0
        assert condition["model_calls"] == 6
        assert condition["tool_calls"] == 6
        assert condition["tool_errors"] == 0
        assert condition["rejected_submissions"] == 0
        assert condition["submitted_samples"] == 1
        assert condition["first_submit_passes"] == 1
        assert condition["tool_usage"]["submit"] == 1
        assert condition["providers"] == {}
        assert condition["recorded_gateway_cost_usd"] is None
        assert condition["resource_runs"] == 0
        assert condition["run_total_tokens"] is None
        assert condition["overall_stderr"] is None
    repeated_summary = summarize_logs([*logs, *logs])
    assert all(row["overall_stderr"] == 0.0 for row in repeated_summary["conditions"])
    assert "Synthetic contract-fixture" in render_markdown(summary)
