from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from apiscope.models import RequestEvent
from apiscope.store import EventStore

EventSink = Callable[[RequestEvent], None]


def make_store_sink(store: EventStore) -> EventSink:
    """Return a synchronous sink that writes each captured event to EventStore."""

    def _sink(event: RequestEvent) -> None:
        store.record_events([event])

    return _sink


class ApiScopeMiddleware:
    """Pure ASGI middleware that records HTTP request latency and status codes."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        service: str,
        sink: EventSink,
        exclude_paths: Iterable[str] = ("/health", "/metrics"),
    ) -> None:
        self.app = app
        self.service = service
        self.sink = sink
        self.exclude_paths = frozenset(exclude_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", "/"))
        if path in self.exclude_paths:
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "GET")).upper()
        trace_id = _extract_trace_id(scope.get("headers", []))
        start = time.perf_counter()
        status_code = 500

        async def _send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, _send_wrapper)
        finally:
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 3)
            event = RequestEvent(
                service=self.service,
                method=method,  # type: ignore[arg-type]
                path=path,
                status_code=status_code,
                latency_ms=elapsed_ms,
                timestamp=datetime.now(UTC),
                trace_id=trace_id,
            )
            self.sink(event)


def _extract_trace_id(headers: Iterable[tuple[bytes, bytes]]) -> str | None:
    for raw_key, raw_val in headers:
        key = raw_key.decode("latin-1").lower()
        if key in {"x-trace-id", "x-request-id"}:
            value = raw_val.decode("latin-1").strip()
            return value or None
    return None
