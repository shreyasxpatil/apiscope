from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from apiscope.analytics import breakdown_by_endpoint, bucket_timeseries, detect_latency_spikes
from apiscope.app import create_app
from apiscope.models import RequestEvent


def _event(
    *,
    service: str = "orders-api",
    method: str = "GET",
    path: str = "/v1/orders",
    status_code: int = 200,
    latency_ms: float = 20.0,
    timestamp: datetime | None = None,
) -> RequestEvent:
    return RequestEvent(
        service=service,
        method=method,  # type: ignore[arg-type]
        path=path,
        status_code=status_code,
        latency_ms=latency_ms,
        timestamp=timestamp or datetime(2026, 12, 31, 10, 0, tzinfo=UTC),
    )


def test_breakdown_by_endpoint_orders_by_volume_then_p95() -> None:
    events = [
        _event(path="/v1/orders", latency_ms=15.0),
        _event(path="/v1/orders", latency_ms=25.0),
        _event(path="/v1/orders", latency_ms=35.0),
        _event(method="POST", path="/v1/checkout", latency_ms=120.0, status_code=500),
        _event(path="/health", latency_ms=2.0),
    ]

    breakdown = breakdown_by_endpoint(events)
    assert [(b.method, b.path, b.summary.total_requests) for b in breakdown] == [
        ("GET", "/v1/orders", 3),
        ("POST", "/v1/checkout", 1),
        ("GET", "/health", 1),
    ]
    assert breakdown[1].summary.error_count == 1


def test_bucket_timeseries_aligns_to_five_minute_buckets() -> None:
    t0 = datetime(2026, 12, 31, 10, 2, 10, tzinfo=UTC)
    t1 = datetime(2026, 12, 31, 10, 4, 50, tzinfo=UTC)
    t2 = datetime(2026, 12, 31, 10, 6, 15, tzinfo=UTC)

    buckets = bucket_timeseries(
        [
            _event(timestamp=t2, latency_ms=50.0),
            _event(timestamp=t0, latency_ms=10.0),
            _event(timestamp=t1, latency_ms=30.0),
        ],
        bucket_minutes=5,
    )

    assert len(buckets) == 2
    assert buckets[0].bucket_start == datetime(2026, 12, 31, 10, 0, tzinfo=UTC)
    assert buckets[0].summary.total_requests == 2
    assert buckets[1].bucket_start == datetime(2026, 12, 31, 10, 5, tzinfo=UTC)
    assert buckets[1].summary.p50_ms == 50.0


def test_detect_latency_spikes_flags_regressed_endpoint() -> None:
    baseline = [_event(path="/v1/search", latency_ms=20.0) for _ in range(5)]
    baseline += [_event(path="/v1/health", latency_ms=5.0) for _ in range(5)]

    recent = [_event(path="/v1/search", latency_ms=90.0) for _ in range(5)]
    recent += [_event(path="/v1/health", latency_ms=6.0) for _ in range(5)]

    spikes = detect_latency_spikes(baseline, recent, ratio_threshold=2.0, min_samples=5)
    assert len(spikes) == 1
    assert spikes[0].path == "/v1/search"
    assert spikes[0].ratio == 4.5


def test_analytics_api_endpoints(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    baseline_ts = (now - timedelta(minutes=30)).isoformat()
    recent_ts = (now - timedelta(minutes=2)).isoformat()

    events = [
        {
            "service": "catalog-api",
            "method": "GET",
            "path": "/v1/items",
            "status_code": 200,
            "latency_ms": 15.0,
            "timestamp": baseline_ts,
        }
        for _ in range(5)
    ] + [
        {
            "service": "catalog-api",
            "method": "GET",
            "path": "/v1/items",
            "status_code": 200,
            "latency_ms": 75.0,
            "timestamp": recent_ts,
        }
        for _ in range(5)
    ]

    app = create_app(db_path=tmp_path / "analytics.db")
    with TestClient(app) as client:
        assert client.post("/v1/events", json={"events": events}).status_code == 202

        endpoints_res = client.get("/v1/metrics/endpoints", params={"service": "catalog-api"})
        assert endpoints_res.status_code == 200
        assert endpoints_res.json()[0]["summary"]["total_requests"] == 10

        series_res = client.get("/v1/metrics/timeseries", params={"bucket_minutes": 10})
        assert series_res.status_code == 200
        assert len(series_res.json()) >= 2

        anomalies_res = client.get("/v1/anomalies", params={"min_samples": 5})
        assert anomalies_res.status_code == 200
        spikes = anomalies_res.json()
        assert len(spikes) == 1
        assert spikes[0]["ratio"] == 5.0
