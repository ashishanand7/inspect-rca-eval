"""Inspect tools exposing bounded, read-only telemetry operations."""

from __future__ import annotations

import json
from typing import Literal

from inspect_ai.tool import Tool, ToolError, tool
from inspect_ai.util import store_as

from inspect_rca_eval.models import parse_prediction
from inspect_rca_eval.state import CaseContext
from inspect_rca_eval.telemetry import TelemetryError, TelemetryStore


def _store() -> TelemetryStore:
    context = store_as(CaseContext)
    if not context.telemetry_dir:
        raise ToolError("case telemetry has not been initialized")
    try:
        return TelemetryStore(context.telemetry_dir, context.timezone)
    except TelemetryError as exc:
        raise ToolError(str(exc)) from exc


def _result(operation: object) -> str:
    return json.dumps(operation, sort_keys=True, separators=(",", ":"))


def _tool_error(exc: TelemetryError) -> ToolError:
    return ToolError(str(exc))


@tool
def list_components() -> Tool:
    async def execute(source: Literal["metric"] = "metric") -> str:
        """List components and files available in metric telemetry.

        Args:
            source: The metric source. This fixed value makes evidence ablations explicit.
        """

        return _result(_store().list_components(source))

    return execute


@tool
def list_metric_series() -> Tool:
    async def execute(
        component: str | None = None,
        name_contains: str | None = None,
        start: str | None = None,
        end: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> str:
        """Page metric series and rank components and within-window changes.

        Args:
            component: Optional exact component identifier.
            name_contains: Optional case-insensitive substring for KPI names.
            start: Optional inclusive incident start in YYYY-MM-DD HH:MM:SS (UTC+8).
            end: Optional inclusive incident end; required when start is provided.
            offset: Zero-based series offset for inspecting later ranked candidates.
            limit: Number of series to return, from 1 to 100. Defaults to 20.
        """

        try:
            return _result(
                _store().list_metric_series(
                    component, name_contains, start, end, offset, limit
                )
            )
        except TelemetryError as exc:
            raise _tool_error(exc) from exc

    return execute


@tool
def summarize_metric() -> Tool:
    async def execute(component: str, kpi: str, start: str, end: str) -> str:
        """Summarize a KPI in a time window against its full-case baseline.

        Baseline percentiles are calculated before time filtering so the query
        cannot accidentally redefine the baseline as the incident itself.

        Args:
            component: Exact component identifier from list_metric_series.
            kpi: Exact KPI name from list_metric_series.
            start: Inclusive start in YYYY-MM-DD HH:MM:SS (UTC+8).
            end: Inclusive end in YYYY-MM-DD HH:MM:SS (UTC+8).
        """

        try:
            return _result(_store().summarize_metric(component, kpi, start, end))
        except TelemetryError as exc:
            raise _tool_error(exc) from exc

    return execute


@tool
def search_logs() -> Tool:
    async def execute(
        start: str,
        end: str,
        component: str | None = None,
        contains: str | None = None,
        limit: int = 5,
    ) -> str:
        """Search targeted logs in a bounded time range; returns 5 rows by default.

        Args:
            start: Inclusive start in YYYY-MM-DD HH:MM:SS (UTC+8).
            end: Inclusive end in YYYY-MM-DD HH:MM:SS (UTC+8).
            component: Exact component identifier, unless contains is provided.
            contains: Case-insensitive message substring, unless component is provided.
            limit: Maximum returned rows, from 1 to 50. Start small and expand if justified.
        """

        try:
            return _result(_store().search_logs(start, end, component, contains, limit))
        except TelemetryError as exc:
            raise _tool_error(exc) from exc

    return execute


@tool
def query_traces() -> Tool:
    async def execute(
        start: str,
        end: str,
        component: str | None = None,
        trace_id: str | None = None,
        limit: int = 5,
    ) -> str:
        """Query targeted trace spans; returns 5 rows by default.

        Args:
            start: Inclusive start in YYYY-MM-DD HH:MM:SS (UTC+8).
            end: Inclusive end in YYYY-MM-DD HH:MM:SS (UTC+8).
            component: Exact component identifier, unless trace_id is provided.
            trace_id: Exact trace identifier, unless component is provided.
            limit: Maximum returned rows, from 1 to 50. Start small and expand if justified.
        """

        try:
            return _result(_store().query_traces(start, end, component, trace_id, limit))
        except TelemetryError as exc:
            raise _tool_error(exc) from exc

    return execute


@tool
def submit_root_cause() -> Tool:
    async def execute(answer: str) -> str:
        """Submit one final numbered JSON object for evaluation.

        Args:
            answer: JSON shaped as {"1": {<all and only requested fields>}}.
        """

        context = store_as(CaseContext)
        parsed = parse_prediction(answer, context.requested_fields)
        if not parsed.format_valid:
            raise ToolError(
                f"submission rejected: {parsed.error}. One numbered key represents one "
                "root-cause object; correct the JSON and submit again."
            )
        return answer

    return execute


def telemetry_tools(
    evidence: Literal["metrics", "metrics-traces", "all"] = "all",
) -> list[Tool]:
    """Build the tool set used for full runs and evidence-source ablations."""

    selected = [list_components(), list_metric_series(), summarize_metric()]
    if evidence in ("metrics-traces", "all"):
        selected.append(query_traces())
    if evidence == "all":
        selected.append(search_logs())
    return selected
