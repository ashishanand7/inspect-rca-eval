"""Typed benchmark inputs and prediction parsing."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

RequestedField = Literal["time", "component", "reason"]

TIME_KEY = "root cause occurrence datetime"
COMPONENT_KEY = "root cause component"
REASON_KEY = "root cause reason"
FIELD_TO_KEY: dict[RequestedField, str] = {
    "time": TIME_KEY,
    "component": COMPONENT_KEY,
    "reason": REASON_KEY,
}


class RootCause(BaseModel):
    """One root cause, with fields matching the OpenRCA answer contract."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    occurrence_time: str | None = Field(
        default=None,
        validation_alias="root cause occurrence datetime",
        serialization_alias="root cause occurrence datetime",
    )
    component: str | None = Field(
        default=None,
        validation_alias="root cause component",
        serialization_alias="root cause component",
    )
    reason: str | None = Field(
        default=None,
        validation_alias="root cause reason",
        serialization_alias="root cause reason",
    )


class BenchmarkTarget(BaseModel):
    """Private labels and the subset of fields requested by a benchmark item."""

    model_config = ConfigDict(extra="forbid")

    root_causes: list[RootCause]
    requested_fields: list[RequestedField]


@dataclass(frozen=True)
class ParsedPrediction:
    """A parsed model response plus its strict-format status."""

    root_causes: list[RootCause]
    format_valid: bool
    error: str | None = None


def parse_event_time(value: str, timezone: str = "Asia/Shanghai") -> datetime:
    """Parse OpenRCA's local wall-clock format into a timezone-aware datetime."""

    parsed = datetime.strptime(value.strip(), "%Y-%m-%d %H:%M:%S")
    return parsed.replace(tzinfo=ZoneInfo(timezone))


def _strip_json_fence(text: str) -> str:
    stripped = text.strip()
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", stripped, flags=re.DOTALL | re.I)
    return match.group(1).strip() if match else stripped


def parse_prediction(
    completion: str,
    requested_fields: list[RequestedField] | None = None,
) -> ParsedPrediction:
    """Parse the numbered JSON object required by OpenRCA.

    Markdown JSON fences are tolerated. Prose, missing sequence numbers, extra
    fields, and a field set that differs from the query are format failures.
    """

    try:
        payload = json.loads(_strip_json_fence(completion))
    except json.JSONDecodeError as exc:
        return ParsedPrediction([], False, f"invalid JSON: {exc.msg}")

    if not isinstance(payload, dict) or not payload:
        return ParsedPrediction([], False, "answer must be a non-empty JSON object")

    keys = list(payload)
    if any(not isinstance(key, str) or not key.isdigit() for key in keys):
        return ParsedPrediction([], False, "root-cause keys must be positive integers")

    ordered_keys = sorted(keys, key=int)
    expected_keys = [str(index) for index in range(1, len(keys) + 1)]
    if ordered_keys != expected_keys:
        return ParsedPrediction([], False, "root-cause keys must be contiguous from 1")

    required_keys = {FIELD_TO_KEY[field] for field in requested_fields or []}
    parsed: list[RootCause] = []
    try:
        for key in ordered_keys:
            item = payload[key]
            if not isinstance(item, dict):
                return ParsedPrediction([], False, f"root cause {key} must be an object")
            if requested_fields is not None and set(item) != required_keys:
                return ParsedPrediction(
                    [],
                    False,
                    f"root cause {key} must contain exactly {sorted(required_keys)}",
                )
            parsed.append(RootCause.model_validate(item))
    except ValueError as exc:
        return ParsedPrediction([], False, f"invalid root-cause object: {exc}")

    return ParsedPrediction(parsed, True)


def serialize_target(target: BenchmarkTarget) -> str:
    """Serialize a target deterministically for Inspect's ``Sample.target``."""

    return target.model_dump_json(by_alias=True, exclude_none=True)


def deserialize_target(value: str) -> BenchmarkTarget:
    """Deserialize a benchmark target from Inspect's text target."""

    return BenchmarkTarget.model_validate_json(value)
