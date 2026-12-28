from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from apiscope.metrics import compute_percentile, summarize_events
from apiscope.models import RequestEvent


def _make_event(
    *,
    status_code: int = 200,
    latency_ms: float = 25.0,
    method: str = "GET",
    path: str = "/v1/orders",
) -> RequestEvent:
    return RequestEvent(
        service="orders-api",
        method=method,  # type: ignore[arg-type]
        path=path,
        status_code=status_code,
        latency_ms=latency_ms,
    )


def test_request_event_normalizes_method_and_timezone() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    ts = datetime(2026, 12, 28, 12, 0, tzinfo=ist)

    event = RequestEvent(
        service="  auth-api  ",
        method="post",  # type: ignore[arg-type]
        path=" /login ",
        status_code=200,
        latency_ms=14.2,
        timestamp=ts,
    )

    assert event.service == "auth-api"
    assert event.method == "POST"
    assert event.path == "/login"
    assert event.timestamp == datetime(2026, 12, 28, 6, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"path": "login"},
        {"status_code": 99},
        {"status_code": 600},
        {"latency_ms": -1.0},
        {"latency_ms": float("nan")},
        {"service": "   "},
    ],
)
def test_request_event_rejects_invalid_fields(kwargs: dict[str, object]) -> None:
    payload: dict[str, object] = {
        "service": "orders-api",
        "method": "GET",
        "path": "/health",
        "status_code": 200,
        "latency_ms": 10.0,
    }
    payload.update(kwargs)

    with pytest.raises(ValidationError):
        RequestEvent(**payload)  # type: ignore[arg-type]


def test_compute_percentile_handles_empty_and_single_value() -> None:
    assert compute_percentile([], 95.0) == 0.0
    assert compute_percentile([42.5], 50.0) == 42.5
    assert compute_percentile([42.5], 99.0) == 42.5


def test_compute_percentile_interpolates_linearly() -> None:
    values = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert compute_percentile(values, 0.0) == 10.0
    assert compute_percentile(values, 50.0) == 30.0
    assert compute_percentile(values, 75.0) == 40.0
    assert compute_percentile(values, 95.0) == pytest.approx(48.0)


def test_summarize_events_empty() -> None:
    summary = summarize_events([])
    assert summary.total_requests == 0
    assert summary.error_count == 0
    assert summary.error_rate == 0.0
    assert summary.p95_ms == 0.0


def test_summarize_events_calculates_metrics_and_error_threshold() -> None:
    events = [
        _make_event(status_code=200, latency_ms=10.0),
        _make_event(status_code=201, latency_ms=20.0),
        _make_event(status_code=404, latency_ms=30.0),
        _make_event(status_code=502, latency_ms=140.0),
    ]

    summary = summarize_events(events)
    assert summary.total_requests == 4
    assert summary.error_count == 1
    assert summary.error_rate == 0.25
    assert summary.avg_latency_ms == 50.0
    assert summary.p50_ms == 25.0
    assert summary.p95_ms == 123.5
    assert summary.p99_ms == 136.7

    strict_summary = summarize_events(events, error_status_min=400)
    assert strict_summary.error_count == 2
    assert strict_summary.error_rate == 0.5
