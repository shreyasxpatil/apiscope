from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class RequestEvent(BaseModel):
    """Single HTTP request telemetry event."""

    service: str = Field(min_length=1, max_length=64)
    method: HttpMethod
    path: str = Field(min_length=1, max_length=512)
    status_code: int = Field(ge=100, le=599)
    latency_ms: float = Field(ge=0.0, allow_inf_nan=False)
    timestamp: datetime = Field(default_factory=_utc_now)
    trace_id: str | None = Field(default=None, max_length=128)

    @field_validator("service", mode="before")
    @classmethod
    def _clean_service(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("method", mode="before")
    @classmethod
    def _normalize_method(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("path", mode="before")
    @classmethod
    def _validate_path(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned.startswith("/"):
                raise ValueError("path must start with '/'")
            return cleaned
        return value

    @field_validator("timestamp")
    @classmethod
    def _ensure_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class BatchIngestRequest(BaseModel):
    """Batch payload accepted by the event ingestion endpoint."""

    events: list[RequestEvent] = Field(min_length=1, max_length=1000)


class IngestResponse(BaseModel):
    """Acknowledgement returned after storing a batch of events."""

    accepted: int = Field(ge=0)


class WindowSummary(BaseModel):
    """Aggregated request volume, error rate, and latency percentiles."""

    total_requests: int = Field(ge=0)
    error_count: int = Field(ge=0)
    error_rate: float = Field(ge=0.0, le=1.0)
    avg_latency_ms: float = Field(ge=0.0)
    p50_ms: float = Field(ge=0.0)
    p95_ms: float = Field(ge=0.0)
    p99_ms: float = Field(ge=0.0)


class EndpointStats(BaseModel):
    """Summary metrics scoped to a single service, method, and path."""

    service: str
    method: HttpMethod
    path: str
    summary: WindowSummary


class TimeBucket(BaseModel):
    """Time-bucketed summary metrics for trend visualization."""

    bucket_start: datetime
    summary: WindowSummary


class LatencySpike(BaseModel):
    """Detected tail-latency regression for a specific endpoint."""

    service: str
    method: HttpMethod
    path: str
    baseline_p95_ms: float = Field(ge=0.0)
    recent_p95_ms: float = Field(ge=0.0)
    ratio: float = Field(ge=0.0)
    recent_requests: int = Field(ge=1)
