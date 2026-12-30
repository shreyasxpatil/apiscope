from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from apiscope.middleware import ApiScopeMiddleware, make_store_sink
from apiscope.models import RequestEvent
from apiscope.store import EventStore


def test_middleware_captures_requests_and_skips_excluded_paths() -> None:
    captured: list[RequestEvent] = []

    target = FastAPI()

    @target.get("/health")
    def health() -> dict[str, str]:
        return {"ok": "yes"}

    @target.get("/v1/ping")
    def ping() -> dict[str, str]:
        return {"pong": "true"}

    @target.post("/v1/fail")
    def fail() -> JSONResponse:
        return JSONResponse({"error": "upstream"}, status_code=502)

    target.add_middleware(
        ApiScopeMiddleware,
        service="gateway-api",
        sink=captured.append,
        exclude_paths=["/health"],
    )

    with TestClient(target) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/v1/ping", headers={"x-trace-id": "trace-abc"}).status_code == 200
        assert client.post("/v1/fail").status_code == 502

    assert len(captured) == 2
    assert captured[0].service == "gateway-api"
    assert captured[0].path == "/v1/ping"
    assert captured[0].status_code == 200
    assert captured[0].trace_id == "trace-abc"
    assert captured[0].latency_ms >= 0.0

    assert captured[1].method == "POST"
    assert captured[1].status_code == 502


def test_make_store_sink_writes_to_event_store() -> None:
    target = FastAPI()

    @target.get("/v1/items")
    def items() -> list[str]:
        return ["a", "b"]

    with EventStore(":memory:") as store:
        target.add_middleware(
            ApiScopeMiddleware,
            service="catalog-api",
            sink=make_store_sink(store),
        )
        with TestClient(target) as client:
            assert client.get("/v1/items").status_code == 200

        assert store.count_events(service="catalog-api") == 1
