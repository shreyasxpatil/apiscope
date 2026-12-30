from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware

from apiscope import __version__
from apiscope.analytics import breakdown_by_endpoint, bucket_timeseries, detect_latency_spikes
from apiscope.metrics import summarize_events
from apiscope.models import (
    BatchIngestRequest,
    EndpointStats,
    IngestResponse,
    LatencySpike,
    TimeBucket,
    WindowSummary,
)
from apiscope.store import EventStore


def _get_store(request: Request) -> EventStore:
    return request.app.state.store  # type: ignore[no-any-return]


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    resolved_db = db_path if db_path is not None else os.getenv("APISCOPE_DB_PATH", "apiscope.db")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        store = EventStore(resolved_db)
        application.state.store = store
        try:
            yield
        finally:
            store.close()

    application = FastAPI(
        title="apiscope",
        version=__version__,
        description="Lightweight API observability and latency analytics service",
        lifespan=lifespan,
    )

    cors_raw = os.getenv("APISCOPE_CORS_ORIGINS", "http://localhost:5173")
    origins = [origin.strip() for origin in cors_raw.split(",") if origin.strip()]
    application.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health")
    def health(request: Request) -> dict[str, object]:
        store = _get_store(request)
        return {"status": "ok", "events_stored": store.count_events()}

    @application.post(
        "/v1/events",
        response_model=IngestResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    def ingest_events(payload: BatchIngestRequest, request: Request) -> IngestResponse:
        store = _get_store(request)
        accepted = store.record_events(payload.events)
        return IngestResponse(accepted=accepted)

    @application.get("/v1/services")
    def list_services(request: Request) -> dict[str, list[str]]:
        store = _get_store(request)
        return {"services": store.list_services()}

    @application.get("/v1/metrics/summary", response_model=WindowSummary)
    def metrics_summary(
        request: Request,
        service: str | None = Query(default=None, min_length=1, max_length=64),
        window_minutes: int = Query(default=60, ge=1, le=10080),
        error_status_min: int = Query(default=500, ge=100, le=599),
    ) -> WindowSummary:
        store = _get_store(request)
        since = datetime.now(UTC) - timedelta(minutes=window_minutes)
        events = store.list_events(service=service, since=since, limit=None)
        return summarize_events(events, error_status_min=error_status_min)

    @application.get("/v1/metrics/endpoints", response_model=list[EndpointStats])
    def metrics_endpoints(
        request: Request,
        service: str | None = Query(default=None, min_length=1, max_length=64),
        window_minutes: int = Query(default=60, ge=1, le=10080),
        error_status_min: int = Query(default=500, ge=100, le=599),
    ) -> list[EndpointStats]:
        store = _get_store(request)
        since = datetime.now(UTC) - timedelta(minutes=window_minutes)
        events = store.list_events(service=service, since=since, limit=None)
        return breakdown_by_endpoint(events, error_status_min=error_status_min)

    @application.get("/v1/metrics/timeseries", response_model=list[TimeBucket])
    def metrics_timeseries(
        request: Request,
        service: str | None = Query(default=None, min_length=1, max_length=64),
        window_minutes: int = Query(default=60, ge=1, le=10080),
        bucket_minutes: int = Query(default=5, ge=1, le=1440),
        error_status_min: int = Query(default=500, ge=100, le=599),
    ) -> list[TimeBucket]:
        store = _get_store(request)
        since = datetime.now(UTC) - timedelta(minutes=window_minutes)
        events = store.list_events(service=service, since=since, limit=None)
        return bucket_timeseries(
            events,
            bucket_minutes=bucket_minutes,
            error_status_min=error_status_min,
        )

    @application.get("/v1/anomalies", response_model=list[LatencySpike])
    def anomalies(
        request: Request,
        service: str | None = Query(default=None, min_length=1, max_length=64),
        recent_minutes: int = Query(default=15, ge=1, le=1440),
        baseline_minutes: int = Query(default=120, ge=5, le=10080),
        ratio_threshold: float = Query(default=2.0, gt=1.0, le=50.0),
        min_samples: int = Query(default=5, ge=1, le=1000),
    ) -> list[LatencySpike]:
        store = _get_store(request)
        now = datetime.now(UTC)
        recent_start = now - timedelta(minutes=recent_minutes)
        baseline_start = recent_start - timedelta(minutes=baseline_minutes)

        baseline_events = store.list_events(
            service=service,
            since=baseline_start,
            until=recent_start,
            limit=None,
        )
        recent_events = store.list_events(
            service=service,
            since=recent_start,
            until=now,
            limit=None,
        )
        return detect_latency_spikes(
            baseline_events,
            recent_events,
            ratio_threshold=ratio_threshold,
            min_samples=min_samples,
        )

    return application


app = create_app()
