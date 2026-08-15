"""Bounded, read-only telemetry queries over OpenRCA-shaped CSV files."""

from __future__ import annotations

import csv
import math
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import fmean
from typing import Any, Literal
from zoneinfo import ZoneInfo

Source = Literal["metric", "log", "trace"]
MAX_ROWS = 50
MAX_COMPONENTS = 500
MAX_RANKED_SERIES = 20
DEFAULT_EVIDENCE_ROWS = 5
MAX_LOG_CHARS = 500

_TIME_COLUMNS = ("timestamp", "startTime")
_COMPONENT_COLUMNS = ("cmdb_id", "serviceName", "service", "bomc_id")
_SERIES_COLUMNS = ("kpi_name", "name")
_IDENTIFIER_COLUMNS = {
    "timestamp",
    "startTime",
    "cmdb_id",
    "serviceName",
    "service",
    "bomc_id",
    "itemid",
    "log_id",
    "log_name",
    "span_id",
    "trace_id",
    "traceId",
    "id",
    "pid",
    "parent_id",
    "parent_span",
    "operation_name",
    "type",
    "status_code",
    "callType",
    "dsName",
}


class TelemetryError(ValueError):
    """Raised for invalid or unavailable telemetry queries."""


@dataclass(frozen=True)
class MetricPoint:
    timestamp: float
    time: str
    component: str
    kpi: str
    value: float
    file: str


def _first(row: dict[str, str], columns: tuple[str, ...]) -> str | None:
    for column in columns:
        value = row.get(column)
        if value not in (None, ""):
            return value
    return None


def parse_timestamp(value: str, timezone: str = "Asia/Shanghai") -> float:
    """Normalize epoch seconds, epoch milliseconds, or OpenRCA wall-clock text."""

    stripped = value.strip()
    try:
        numeric = float(stripped)
        return numeric / 1000 if abs(numeric) >= 100_000_000_000 else numeric
    except ValueError:
        pass
    try:
        parsed = datetime.strptime(stripped, "%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise TelemetryError(f"unsupported timestamp: {value!r}") from exc
    return parsed.replace(tzinfo=ZoneInfo(timezone)).timestamp()


def format_timestamp(value: float, timezone: str = "Asia/Shanghai") -> str:
    """Format a normalized epoch in the benchmark timezone."""

    return datetime.fromtimestamp(value, ZoneInfo(timezone)).strftime("%Y-%m-%d %H:%M:%S")


def _percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


class TelemetryStore:
    """Query only telemetry beneath one benchmark-controlled case directory."""

    def __init__(self, root: str | Path, timezone: str = "Asia/Shanghai") -> None:
        self.root = Path(root).resolve()
        self.timezone = timezone
        if not self.root.is_dir():
            raise TelemetryError(f"telemetry directory not found: {self.root}")

    def _files(self, source: Source) -> list[Path]:
        source_dir = (self.root / source).resolve()
        if source_dir.parent != self.root or not source_dir.is_dir():
            return []
        return sorted(path for path in source_dir.glob("*.csv") if path.is_file())

    @staticmethod
    def _rows(path: Path) -> Iterator[dict[str, str]]:
        with path.open(encoding="utf-8", newline="") as handle:
            yield from csv.DictReader(handle)

    def list_components(self, source: Source = "metric") -> dict[str, Any]:
        """List component identifiers and source files without returning raw rows."""

        components: set[str] = set()
        files = self._files(source)
        for path in files:
            for row in self._rows(path):
                component = _first(row, _COMPONENT_COLUMNS)
                if component is None and source == "metric":
                    component = path.stem.removeprefix("metric_")
                if component:
                    components.add(component)
        ordered = sorted(components)
        return {
            "source": source,
            "files": [path.name for path in files],
            "components": ordered[:MAX_COMPONENTS],
            "truncated": len(ordered) > MAX_COMPONENTS,
        }

    def _metric_points(self) -> Iterator[MetricPoint]:
        for path in self._files("metric"):
            for row in self._rows(path):
                raw_time = _first(row, _TIME_COLUMNS)
                component = _first(row, _COMPONENT_COLUMNS) or path.stem.removeprefix("metric_")
                if raw_time is None:
                    continue
                try:
                    timestamp = parse_timestamp(raw_time, self.timezone)
                except TelemetryError:
                    continue
                series_name = _first(row, _SERIES_COLUMNS)
                if series_name is not None:
                    try:
                        value = float(row["value"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    yield MetricPoint(
                        timestamp,
                        format_timestamp(timestamp, self.timezone),
                        component,
                        series_name,
                        value,
                        path.name,
                    )
                    continue
                for key, raw_value in row.items():
                    if key in _IDENTIFIER_COLUMNS or raw_value in (None, ""):
                        continue
                    try:
                        value = float(raw_value)
                    except ValueError:
                        continue
                    yield MetricPoint(
                        timestamp,
                        format_timestamp(timestamp, self.timezone),
                        component,
                        key,
                        value,
                        path.name,
                    )

    def list_metric_series(
        self,
        component: str | None = None,
        name_contains: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        """List series, optionally ranking anomalies in an incident window."""

        if (start is None) != (end is None):
            raise TelemetryError("start and end must be provided together")
        start_ts = parse_timestamp(start, self.timezone) if start is not None else None
        end_ts = parse_timestamp(end, self.timezone) if end is not None else None
        if start_ts is not None and end_ts is not None and end_ts < start_ts:
            raise TelemetryError("end must not be earlier than start")
        observations: dict[tuple[str, str], list[MetricPoint]] = {}
        needle = name_contains.casefold() if name_contains else None
        for point in self._metric_points():
            if component is not None and point.component != component:
                continue
            if needle is not None and needle not in point.kpi.casefold():
                continue
            key = (point.component, point.kpi)
            observations.setdefault(key, []).append(point)
        series: list[dict[str, Any]] = []
        for key, points in observations.items():
            item: dict[str, Any] = {
                "component": key[0],
                "kpi": key[1],
                "observations": len(points),
            }
            if start_ts is not None and end_ts is not None:
                window = [point.value for point in points if start_ts <= point.timestamp <= end_ts]
                baseline = [
                    point.value for point in points if not start_ts <= point.timestamp <= end_ts
                ]
                if not window or not baseline:
                    continue
                low = _percentile(baseline, 0.05)
                median = _percentile(baseline, 0.50)
                high = _percentile(baseline, 0.95)
                window_min, window_max = min(window), max(window)
                scale = max(high - low, abs(median) * 0.01, 1e-6)
                high_severity = math.log1p(max(0.0, (window_max - high) / scale))
                low_severity = math.log1p(max(0.0, (low - window_min) / scale))
                high_persistence = sum(value > high for value in window) / len(window)
                low_persistence = sum(value < low for value in window) / len(window)
                high_score = high_severity * high_persistence
                low_score = low_severity * low_persistence
                score = max(high_score, low_score)
                item.update(
                    {
                        "window_count": len(window),
                        "window_min": round(window_min, 6),
                        "window_max": round(window_max, 6),
                        "baseline_p05": round(low, 6),
                        "baseline_p50": round(median, 6),
                        "baseline_p95": round(high, 6),
                        "anomaly_persistence": round(
                            max(
                                high_persistence
                                if high_score >= low_score
                                else low_persistence,
                                0.0,
                            ),
                            6,
                        ),
                        "anomaly_direction": (
                            "high" if high_score > low_score else "low" if low_score else "none"
                        ),
                        "anomaly_score": round(score, 6),
                    }
                )
            series.append(item)
        if start_ts is not None:
            series.sort(
                key=lambda item: (
                    -float(item["anomaly_score"]),
                    str(item["component"]),
                    str(item["kpi"]),
                )
            )
        else:
            series.sort(key=lambda item: (str(item["component"]), str(item["kpi"])))
        result_limit = MAX_RANKED_SERIES if start_ts is not None else 200
        return {
            "series": series[:result_limit],
            "truncated": len(series) > result_limit,
            "returned_limit": result_limit,
        }

    def summarize_metric(
        self,
        component: str,
        kpi: str,
        start: str,
        end: str,
    ) -> dict[str, Any]:
        """Summarize a series, deriving baselines before applying the incident window."""

        start_ts = parse_timestamp(start, self.timezone)
        end_ts = parse_timestamp(end, self.timezone)
        if end_ts < start_ts:
            raise TelemetryError("end must not be earlier than start")
        all_points = [
            point
            for point in self._metric_points()
            if point.component == component and point.kpi == kpi
        ]
        if not all_points:
            raise TelemetryError(f"metric series not found: {component}/{kpi}")
        baseline = [point.value for point in all_points]
        low, median, high = (
            _percentile(baseline, 0.05),
            _percentile(baseline, 0.50),
            _percentile(baseline, 0.95),
        )
        window = [point for point in all_points if start_ts <= point.timestamp <= end_ts]
        if not window:
            raise TelemetryError("metric series has no observations in the requested window")
        extreme = max(window, key=lambda point: abs(point.value - median))
        anomaly = "high" if extreme.value > high else "low" if extreme.value < low else "none"
        return {
            "component": component,
            "kpi": kpi,
            "baseline_scope": "all observations in the selected telemetry directory",
            "baseline_count": len(baseline),
            "baseline_p05": low,
            "baseline_p50": median,
            "baseline_p95": high,
            "window": {"start": start, "end": end, "count": len(window)},
            "window_min": min(point.value for point in window),
            "window_mean": fmean(point.value for point in window),
            "window_max": max(point.value for point in window),
            "largest_deviation": {
                "time": extreme.time,
                "value": extreme.value,
                "relative_to_baseline": anomaly,
            },
        }

    def search_logs(
        self,
        start: str,
        end: str,
        component: str | None = None,
        contains: str | None = None,
        limit: int = DEFAULT_EVIDENCE_ROWS,
    ) -> dict[str, Any]:
        """Return a bounded set of matching log rows."""

        limit = _validated_limit(limit)
        if component is None and contains is None:
            raise TelemetryError("search_logs requires component or contains")
        start_ts, end_ts = parse_timestamp(start, self.timezone), parse_timestamp(
            end, self.timezone
        )
        needle = contains.casefold() if contains else None
        matches: list[dict[str, Any]] = []
        total = 0
        for path in self._files("log"):
            for row in self._rows(path):
                raw_time = _first(row, _TIME_COLUMNS)
                row_component = _first(row, _COMPONENT_COLUMNS)
                if raw_time is None:
                    continue
                try:
                    timestamp = parse_timestamp(raw_time, self.timezone)
                except TelemetryError:
                    continue
                if not start_ts <= timestamp <= end_ts:
                    continue
                if component is not None and row_component != component:
                    continue
                message = " ".join(
                    value for key, value in row.items() if key not in _IDENTIFIER_COLUMNS and value
                )
                if needle is not None and needle not in message.casefold():
                    continue
                total += 1
                if len(matches) < limit:
                    matches.append(
                        {
                            "time": format_timestamp(timestamp, self.timezone),
                            "component": row_component,
                            "message": message[:MAX_LOG_CHARS],
                            "message_truncated": len(message) > MAX_LOG_CHARS,
                            "file": path.name,
                        }
                    )
                if total > limit:
                    return {
                        "matches": matches,
                        "total_matches": total,
                        "total_matches_is_lower_bound": True,
                        "truncated": True,
                    }
        return {
            "matches": matches,
            "total_matches": total,
            "total_matches_is_lower_bound": False,
            "truncated": False,
        }

    def query_traces(
        self,
        start: str,
        end: str,
        component: str | None = None,
        trace_id: str | None = None,
        limit: int = DEFAULT_EVIDENCE_ROWS,
    ) -> dict[str, Any]:
        """Return a bounded, normalized set of trace spans."""

        limit = _validated_limit(limit)
        if component is None and trace_id is None:
            raise TelemetryError("query_traces requires component or trace_id")
        start_ts, end_ts = parse_timestamp(start, self.timezone), parse_timestamp(
            end, self.timezone
        )
        matches: list[dict[str, Any]] = []
        total = 0
        for path in self._files("trace"):
            for row in self._rows(path):
                raw_time = _first(row, _TIME_COLUMNS)
                row_component = _first(row, _COMPONENT_COLUMNS)
                row_trace = row.get("trace_id") or row.get("traceId")
                if raw_time is None:
                    continue
                try:
                    timestamp = parse_timestamp(raw_time, self.timezone)
                except TelemetryError:
                    continue
                if not start_ts <= timestamp <= end_ts:
                    continue
                if component is not None and row_component != component:
                    continue
                if trace_id is not None and row_trace != trace_id:
                    continue
                total += 1
                if len(matches) < limit:
                    matches.append(
                        {
                            "time": format_timestamp(timestamp, self.timezone),
                            "component": row_component,
                            "trace_id": row_trace,
                            "span_id": row.get("span_id") or row.get("id"),
                            "parent_span": row.get("parent_id")
                            or row.get("parent_span")
                            or row.get("pid"),
                            "duration": row.get("duration") or row.get("elapsedTime"),
                            "status": row.get("status_code") or row.get("success"),
                            "operation": row.get("operation_name")
                            or row.get("callType")
                            or row.get("dsName"),
                            "file": path.name,
                        }
                    )
                if total > limit:
                    return {
                        "spans": matches,
                        "total_matches": total,
                        "total_matches_is_lower_bound": True,
                        "truncated": True,
                    }
        return {
            "spans": matches,
            "total_matches": total,
            "total_matches_is_lower_bound": False,
            "truncated": False,
        }


def _validated_limit(limit: int) -> int:
    if not 1 <= limit <= MAX_ROWS:
        raise TelemetryError(f"limit must be between 1 and {MAX_ROWS}")
    return limit
