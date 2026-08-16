"""Per-sample state shared by the setup solver and telemetry tools."""

from __future__ import annotations

from inspect_ai.solver import Generate, Solver, TaskState, solver
from inspect_ai.util import StoreModel, store_as
from pydantic import Field

from inspect_rca_eval.models import RequestedField


class CaseContext(StoreModel):
    """Non-label case data persisted in Inspect's sample-local store."""

    telemetry_dir: str = ""
    window_start: str = ""
    window_end: str = ""
    timezone: str = "Asia/Shanghai"
    case_id: str = ""
    requested_fields: list[RequestedField] = Field(default_factory=list)


@solver
def prepare_case() -> Solver:
    """Place benchmark-controlled paths and time bounds into sample-local state."""

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        del generate
        required = (
            "telemetry_dir",
            "window_start",
            "window_end",
            "case_id",
            "requested_fields",
        )
        missing = [key for key in required if not state.metadata.get(key)]
        if missing:
            raise ValueError(f"sample metadata is missing: {', '.join(missing)}")
        context = store_as(CaseContext)
        context.telemetry_dir = str(state.metadata["telemetry_dir"])
        context.window_start = str(state.metadata["window_start"])
        context.window_end = str(state.metadata["window_end"])
        context.timezone = str(state.metadata.get("timezone", "Asia/Shanghai"))
        context.case_id = str(state.metadata["case_id"])
        context.requested_fields = list(state.metadata["requested_fields"])
        return state

    return solve
