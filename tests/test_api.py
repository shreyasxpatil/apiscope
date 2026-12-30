from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from apiscope.app import create_app


def test_health_and_empty_summary(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "api.db")
    with TestClient(app) as client:
        health_res = client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json() == {"status": "ok", "events_stored": 0}

        summary_res = client.get("/v1/metrics/summary")
        assert summary_res.status_code == 200
        assert summary_res.json()["total_requests"] == 0


def test_ingest_and_query_summary_filters_by_service_and_window(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    old_ts = (now - timedelta(hours=3)).isoformat()
    recent_ts = (now - timedelta(minutes=5)).isoformat()

    app = create_app(db_path=tmp_path / "api.db")
    with TestClient(app) as client:
        payload = {
            "events": [
                {
                    "service": "orders-api",
                    "method": "get",
                    "path": "/v1/orders",
                    "status_code": 200,
                    "latency_ms": 20.0,
                    "timestamp": recent_ts,
                },
                {
                    "service": "orders-api",
                    "method": "POST",
                    "path": "/v1/orders",
                    "status_code": 503,
                    "latency_ms": 180.0,
                    "timestamp": recent_ts,
                },
                {
                    "service": "orders-api",
                    "method": "GET",
                    "path": "/v1/orders",
                    "status_code": 200,
                    "latency_ms": 500.0,
                    "timestamp": old_ts,
                },
                {
                    "service": "auth-api",
                    "method": "POST",
                    "path": "/v1/login",
                    "status_code": 200,
                    "latency_ms": 15.0,
                    "timestamp": recent_ts,
                },
            ]
        }

        ingest_res = client.post("/v1/events", json=payload)
        assert ingest_res.status_code == 202
        assert ingest_res.json() == {"accepted": 4}

        services_res = client.get("/v1/services")
        assert services_res.status_code == 200
        assert services_res.json() == {"services": ["auth-api", "orders-api"]}

        orders_res = client.get(
            "/v1/metrics/summary",
            params={"service": "orders-api", "window_minutes": 60},
        )
        assert orders_res.status_code == 200
        body = orders_res.json()
        assert body["total_requests"] == 2
        assert body["error_count"] == 1
        assert body["error_rate"] == 0.5
        assert body["avg_latency_ms"] == 100.0
        assert body["p50_ms"] == 100.0


def test_ingest_rejects_empty_or_invalid_batch(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "api.db")
    with TestClient(app) as client:
        empty_res = client.post("/v1/events", json={"events": []})
        assert empty_res.status_code == 422

        bad_path_res = client.post(
            "/v1/events",
            json={
                "events": [
                    {
                        "service": "orders-api",
                        "method": "GET",
                        "path": "no-leading-slash",
                        "status_code": 200,
                        "latency_ms": 10.0,
                    }
                ]
            },
        )
        assert bad_path_res.status_code == 422
