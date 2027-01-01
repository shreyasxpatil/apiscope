from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from apiscope.models import RequestEvent
from apiscope.store import EventStore


def _event(
    *,
    service: str = "orders-api",
    method: str = "GET",
    path: str = "/v1/orders",
    status_code: int = 200,
    latency_ms: float = 18.5,
    timestamp: datetime | None = None,
    trace_id: str | None = None,
) -> RequestEvent:
    return RequestEvent(
        service=service,
        method=method,  # type: ignore[arg-type]
        path=path,
        status_code=status_code,
        latency_ms=latency_ms,
        timestamp=timestamp or datetime(2026, 12, 29, 10, 0, tzinfo=UTC),
        trace_id=trace_id,
    )


def test_store_persists_and_counts_events(tmp_path: Path) -> None:
    db_file = tmp_path / "telemetry.db"
    events = [
        _event(service="orders-api", latency_ms=12.4, trace_id="tr-1"),
        _event(service="auth-api", method="POST", path="/v1/token", status_code=201),
    ]

    with EventStore(db_file) as store:
        inserted = store.record_events(events)
        assert inserted == 2

    with EventStore(db_file) as reopened:
        assert reopened.count_events() == 2
        assert reopened.count_events(service="orders-api") == 1
        assert reopened.list_services() == ["auth-api", "orders-api"]
        loaded = reopened.list_events()
        assert len(loaded) == 2
        assert loaded[0].trace_id == "tr-1"


def test_store_filters_by_service_and_time_window(tmp_path: Path) -> None:
    base = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    events = [
        _event(service="orders-api", timestamp=base - timedelta(minutes=30), latency_ms=10.0),
        _event(service="orders-api", timestamp=base - timedelta(minutes=10), latency_ms=20.0),
        _event(service="billing-api", timestamp=base - timedelta(minutes=5), latency_ms=30.0),
        _event(service="orders-api", timestamp=base + timedelta(minutes=5), latency_ms=40.0),
    ]

    with EventStore(tmp_path / "window.db") as store:
        store.record_events(events)

        windowed = store.list_events(
            service="orders-api",
            since=base - timedelta(minutes=15),
            until=base,
        )

        assert len(windowed) == 1
        assert windowed[0].latency_ms == 20.0


def test_store_handles_empty_batch() -> None:
    with EventStore(":memory:") as store:
        assert store.record_events([]) == 0
        assert store.count_events() == 0
        assert store.list_services() == []


def test_store_supports_concurrent_reads(tmp_path: Path) -> None:
    with EventStore(tmp_path / "concurrent.db") as store:
        store.record_events([_event(latency_ms=float(i)) for i in range(1, 51)])

        def _query(_: int) -> int:
            return len(store.list_events())

        with ThreadPoolExecutor(max_workers=8) as pool:
            counts = list(pool.map(_query, range(24)))

        assert counts == [50] * 24
