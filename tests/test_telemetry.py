from __future__ import annotations

import pytest

from inspect_rca_eval.dataset import FIXTURE_ROOT
from inspect_rca_eval.telemetry import TelemetryError, TelemetryStore, parse_timestamp


def _case(name: str) -> TelemetryStore:
    return TelemetryStore(FIXTURE_ROOT / "cases" / name)


def test_seconds_milliseconds_and_local_times_normalize() -> None:
    assert parse_timestamp("1614852540") == parse_timestamp("1614852540000")
    assert parse_timestamp("2021-03-04 18:09:00") == 1614852540


def test_metric_summary_uses_outside_window_reference_and_onset() -> None:
    result = _case("bank-memory").summarize_metric(
        "Redis02", "memory_used_pct", "2021-03-04 18:00:00", "2021-03-04 18:30:00"
    )
    assert result["baseline_scope"] == "observations outside the selected incident window"
    assert result["baseline_count"] == 6
    assert result["window_max"] == 98
    assert result["largest_deviation"]["relative_to_baseline"] == "high"
    assert result["first_material_anomaly"]["time"] == "2021-03-04 18:09:00"
    assert result["material_anomaly_runs"][0]["start"] == "2021-03-04 18:09:00"


def test_wide_and_long_metric_schemas_are_discovered() -> None:
    bank = _case("bank-memory").list_metric_series()
    market = _case("market-latency").list_metric_series()
    telecom = _case("telecom-db").list_metric_series()
    assert {item["kpi"] for item in bank["series"]} >= {"memory_used_pct", "mrt"}
    assert any(item["component"] == "app" for item in bank["series"])
    assert {item["kpi"] for item in market["series"]} >= {
        "network_receive_latency_ms",
        "mrt",
    }
    assert {item["kpi"] for item in telecom["series"]} >= {
        "active_db_connections",
        "avg_time",
    }


def test_metric_series_can_rank_window_anomalies() -> None:
    result = _case("bank-memory").list_metric_series(
        start="2021-03-04 18:00:00",
        end="2021-03-04 18:30:00",
    )
    scores = [item["anomaly_score"] for item in result["series"]]
    assert scores == sorted(scores, reverse=True)
    root = next(
        item
        for item in result["series"]
        if item["component"] == "Redis02" and item["kpi"] == "memory_used_pct"
    )
    assert root["anomaly_direction"] == "high"
    assert root["window_count"] > 0


def test_metric_series_supports_paging_and_component_rankings() -> None:
    first = _case("bank-memory").list_metric_series(
        start="2021-03-04 18:00:00",
        end="2021-03-04 18:30:00",
        limit=1,
    )
    second = _case("bank-memory").list_metric_series(
        start="2021-03-04 18:00:00",
        end="2021-03-04 18:30:00",
        offset=1,
        limit=1,
    )
    assert first["total_series"] == 2
    assert first["next_offset"] == 1
    assert first["truncated"]
    assert second["next_offset"] is None
    assert first["series"] != second["series"]
    assert first["component_rankings"][0]["component"] == "Redis02"
    assert first["component_rankings"][0]["top_series"][0]["kpi"] == "memory_used_pct"
    change = first["change_candidates"][0]
    assert change["component"] == "Redis02"
    assert change["kpi"] == "memory_used_pct"
    assert change["first_material_anomaly_time"] == "2021-03-04 18:09:00"
    assert change["longest_material_anomaly_run"] == 5
    assert change["anomaly_score"] > 0


def test_logs_and_traces_are_bounded_and_normalized() -> None:
    market = _case("market-latency")
    logs = market.search_logs(
        "2022-03-20 17:00:00", "2022-03-20 17:30:00", contains="latency", limit=1
    )
    assert len(logs["matches"]) == 1
    assert logs["total_matches"] == 2
    assert logs["total_matches_is_lower_bound"]
    assert logs["truncated"]

    traces = market.query_traces(
        "2022-03-20 17:00:00", "2022-03-20 17:30:00", component="adservice-1"
    )
    assert traces["total_matches"] == 3
    assert traces["spans"][1]["trace_id"] == "mtrace2"


def test_invalid_query_bounds_fail_closed() -> None:
    with pytest.raises(TelemetryError, match="between 1 and 50"):
        _case("bank-memory").search_logs(
            "2021-03-04 18:00:00", "2021-03-04 18:30:00", limit=51
        )
    with pytest.raises(TelemetryError, match="requires component or contains"):
        _case("bank-memory").search_logs(
            "2021-03-04 18:00:00", "2021-03-04 18:30:00"
        )
    with pytest.raises(TelemetryError, match="requires component or trace_id"):
        _case("bank-memory").query_traces(
            "2021-03-04 18:00:00", "2021-03-04 18:30:00"
        )
    with pytest.raises(TelemetryError, match="non-negative"):
        _case("bank-memory").list_metric_series(offset=-1)
    with pytest.raises(TelemetryError, match="between 1 and 100"):
        _case("bank-memory").list_metric_series(limit=101)
