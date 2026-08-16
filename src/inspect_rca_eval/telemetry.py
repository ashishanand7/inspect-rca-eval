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
MAX_SERIES_PAGE = 100
DEFAULT_SERIES_PAGE = 20
MAX_RANKED_COMPONENTS = 20
MAX_CHANGE_CANDIDATES = 10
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


def _anomaly_direction(value: float, low: float, high: float) -> Literal["high", "low"] | None:
    if value > high:
        return "high"
    if value < low:
        return "low"
    return None


def _anomaly_runs(
    points: list[MetricPoint], low: float, high: float
) -> list[dict[str, Any]]:
    """Return chronological, same-direction runs outside the reference band."""

    runs: list[dict[str, Any]] = []
    current_direction: Literal["high", "low"] | None = None
    current: list[MetricPoint] = []

    def flush() -> None:
        if not current or current_direction is None:
            return
        runs.append(
            {
                "start": current[0].time,
                "end": current[-1].time,
                "count": len(current),
                "relative_to_baseline": current_direction,
            }
        )

    for point in points:
        direction = _anomaly_direction(point.value, low, high)
        if direction is None:
            flush()
            current_direction = None
            current = []
        elif direction != current_direction:
            flush()
            current_direction = direction
            current = [point]
        else:
            current.append(point)
    flush()
    return runs


def _component_rankings(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate series-level scores into a bounded, actionable component view."""

    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in series:
        grouped.setdefault(str(item["component"]), []).append(item)

    summaries: list[dict[str, Any]] = []
    for component, items in grouped.items():
        ordered = sorted(
            items,
            key=lambda item: (-float(item.get("anomaly_score", 0.0)), str(item["kpi"])),
        )
        top = ordered[:3]
        scores = [float(item.get("anomaly_score", 0.0)) for item in top]
        summaries.append(
            {
                "component": component,
                "max_anomaly_score": round(scores[0], 6),
                "top3_mean_anomaly_score": round(fmean(scores), 6),
                "top_series": [
                    {
                        "kpi": item["kpi"],
                        "anomaly_score": item["anomaly_score"],
                    }
                    for item in top
                ],
            }
        )
    summaries.sort(
        key=lambda item: (
            -float(item["max_anomaly_score"]),
            -float(item["top3_mean_anomaly_score"]),
            str(item["component"]),
        )
    )
    for rank, item in enumerate(summaries, start=1):
        item["rank"] = rank
    return summaries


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
        offset: int = 0,
        limit: int = DEFAULT_SERIES_PAGE,
    ) -> dict[str, Any]:
        """List series, optionally ranking anomalies in an incident window."""

        if offset < 0:
            raise TelemetryError("offset must be non-negative")
        if not 1 <= limit <= MAX_SERIES_PAGE:
            raise TelemetryError(f"limit must be between 1 and {MAX_SERIES_PAGE}")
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
                window_points = sorted(
                    (
                        point
                        for point in points
                        if start_ts <= point.timestamp <= end_ts
                    ),
                    key=lambda point: point.timestamp,
                )
                window = [point.value for point in window_points]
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
                material_low, material_high = low - (2 * scale), high + (2 * scale)
                material_runs = _anomaly_runs(window_points, material_low, material_high)
                first_material_time = (
                    str(material_runs[0]["start"]) if material_runs else None
                )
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
                        "first_material_anomaly_time": first_material_time,
                        "material_anomaly_run_count": len(material_runs),
                        "longest_material_anomaly_run": max(
                            (int(run["count"]) for run in material_runs), default=0
                        ),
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
        raw_page = series[offset : offset + limit]
        page = (
            [
                {
                    key: item[key]
                    for key in (
                        "component",
                        "kpi",
                        "window_count",
                        "anomaly_score",
                        "anomaly_direction",
                        "anomaly_persistence",
                        "first_material_anomaly_time",
                        "longest_material_anomaly_run",
                    )
                }
                for item in raw_page
            ]
            if start_ts is not None
            else raw_page
        )
        next_offset = offset + len(page)
        truncated = next_offset < len(series)
        result: dict[str, Any] = {
            "series": page,
            "total_series": len(series),
            "offset": offset,
            "returned_count": len(page),
            "returned_limit": limit,
            "next_offset": next_offset if truncated else None,
            "truncated": truncated,
        }
        if start_ts is not None:
            component_rankings = _component_rankings(series)
            change_candidates = [
                {
                    "component": item["component"],
                    "kpi": item["kpi"],
                    "anomaly_score": item["anomaly_score"],
                    "first_material_anomaly_time": item[
                        "first_material_anomaly_time"
                    ],
                    "longest_material_anomaly_run": item[
                        "longest_material_anomaly_run"
                    ],
                }
                for item in series
                if item["first_material_anomaly_time"] is not None
                and parse_timestamp(
                    str(item["first_material_anomaly_time"]), self.timezone
                )
                > start_ts
            ]
            change_candidates.sort(
                key=lambda item: (
                    -float(item["anomaly_score"]),
                    -int(item["longest_material_anomaly_run"]),
                    str(item["component"]),
                    str(item["kpi"]),
                )
            )
            result.update(
                {
                    "change_candidates": change_candidates[:MAX_CHANGE_CANDIDATES],
                    "change_candidates_total": len(change_candidates),
                    "change_candidates_truncated": (
                        len(change_candidates) > MAX_CHANGE_CANDIDATES
                    ),
                    "component_rankings": component_rankings[:MAX_RANKED_COMPONENTS],
                    "component_rankings_total": len(component_rankings),
                    "component_rankings_truncated": (
                        len(component_rankings) > MAX_RANKED_COMPONENTS
                    ),
                }
            )
        return result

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
        all_points.sort(key=lambda point: point.timestamp)
        window = [point for point in all_points if start_ts <= point.timestamp <= end_ts]
        if not window:
            raise TelemetryError("metric series has no observations in the requested window")
        reference = [
            point.value for point in all_points if not start_ts <= point.timestamp <= end_ts
        ]
        baseline = reference or [point.value for point in all_points]
        low, median, high = (
            _percentile(baseline, 0.05),
            _percentile(baseline, 0.50),
            _percentile(baseline, 0.95),
        )
        extreme = max(window, key=lambda point: abs(point.value - median))
        anomaly = "high" if extreme.value > high else "low" if extreme.value < low else "none"
        anomaly_points = [
            (point, _anomaly_direction(point.value, low, high)) for point in window
        ]
        anomaly_points = [(point, direction) for point, direction in anomaly_points if direction]
        anomaly_runs = _anomaly_runs(window, low, high)
        first_anomaly = anomaly_points[0] if anomaly_points else None
        scale = max(high - low, abs(median) * 0.01, 1e-6)
        material_low, material_high = low - (2 * scale), high + (2 * scale)
        material_points = [
            (point, _anomaly_direction(point.value, material_low, material_high))
            for point in window
        ]
        material_points = [
            (point, direction) for point, direction in material_points if direction
        ]
        material_runs = _anomaly_runs(window, material_low, material_high)
        first_material = material_points[0] if material_points else None
        return {
            "component": component,
            "kpi": kpi,
            "baseline_scope": (
                "observations outside the selected incident window"
                if reference
                else "all observations; no outside-window reference was available"
            ),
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
            "anomalous_count": len(anomaly_points),
            "anomalous_fraction": round(len(anomaly_points) / len(window), 6),
            "first_anomaly": (
                {
                    "time": first_anomaly[0].time,
                    "value": first_anomaly[0].value,
                    "relative_to_baseline": first_anomaly[1],
                }
                if first_anomaly
                else None
            ),
            "anomaly_runs": anomaly_runs[:10],
            "anomaly_runs_truncated": len(anomaly_runs) > 10,
            "material_anomaly_thresholds": {
                "low": material_low,
                "high": material_high,
                "definition": "outside the reference p05/p95 band by two robust band widths",
            },
            "first_material_anomaly": (
                {
                    "time": first_material[0].time,
                    "value": first_material[0].value,
                    "relative_to_baseline": first_material[1],
                }
                if first_material
                else None
            ),
            "material_anomaly_runs": material_runs[:10],
            "material_anomaly_runs_truncated": len(material_runs) > 10,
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
