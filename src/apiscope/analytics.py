from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime

from apiscope.metrics import summarize_events
from apiscope.models import EndpointStats, HttpMethod, LatencySpike, RequestEvent, TimeBucket

EndpointKey = tuple[str, HttpMethod, str]


def _floor_to_bucket(ts: datetime, bucket_minutes: int) -> datetime:
    utc_ts = ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)
    epoch_seconds = int(utc_ts.timestamp())
    bucket_seconds = bucket_minutes * 60
    floored = epoch_seconds - (epoch_seconds % bucket_seconds)
    return datetime.fromtimestamp(floored, tz=UTC)


def breakdown_by_endpoint(
    events: Iterable[RequestEvent],
    *,
    error_status_min: int = 500,
) -> list[EndpointStats]:
    """Group events by (service, method, path) and summarize each endpoint."""
    grouped: dict[EndpointKey, list[RequestEvent]] = defaultdict(list)
    for event in events:
        grouped[(event.service, event.method, event.path)].append(event)

    stats = [
        EndpointStats(
            service=service,
            method=method,
            path=path,
            summary=summarize_events(group, error_status_min=error_status_min),
        )
        for (service, method, path), group in grouped.items()
    ]

    stats.sort(
        key=lambda item: (-item.summary.total_requests, -item.summary.p95_ms, item.path)
    )
    return stats


def bucket_timeseries(
    events: Iterable[RequestEvent],
    *,
    bucket_minutes: int = 5,
    error_status_min: int = 500,
) -> list[TimeBucket]:
    """Aggregate events into chronological fixed-width UTC time buckets."""
    if bucket_minutes < 1:
        raise ValueError("bucket_minutes must be at least 1")

    buckets: dict[datetime, list[RequestEvent]] = defaultdict(list)
    for event in events:
        key = _floor_to_bucket(event.timestamp, bucket_minutes)
        buckets[key].append(event)

    return [
        TimeBucket(
            bucket_start=bucket_start,
            summary=summarize_events(group, error_status_min=error_status_min),
        )
        for bucket_start, group in sorted(buckets.items(), key=lambda pair: pair[0])
    ]


def detect_latency_spikes(
    baseline_events: Iterable[RequestEvent],
    recent_events: Iterable[RequestEvent],
    *,
    ratio_threshold: float = 2.0,
    min_samples: int = 5,
) -> list[LatencySpike]:
    """Flag endpoints whose recent p95 latency regressed against a baseline window."""
    if ratio_threshold <= 1.0:
        raise ValueError("ratio_threshold must be greater than 1.0")
    if min_samples < 1:
        raise ValueError("min_samples must be at least 1")

    baseline_map = {
        (item.service, item.method, item.path): item.summary
        for item in breakdown_by_endpoint(baseline_events)
        if item.summary.total_requests >= min_samples and item.summary.p95_ms > 0.0
    }

    spikes: list[LatencySpike] = []
    for item in breakdown_by_endpoint(recent_events):
        if item.summary.total_requests < min_samples:
            continue

        baseline = baseline_map.get((item.service, item.method, item.path))
        if baseline is None:
            continue

        ratio = item.summary.p95_ms / baseline.p95_ms
        if ratio >= ratio_threshold:
            spikes.append(
                LatencySpike(
                    service=item.service,
                    method=item.method,
                    path=item.path,
                    baseline_p95_ms=baseline.p95_ms,
                    recent_p95_ms=item.summary.p95_ms,
                    ratio=round(ratio, 2),
                    recent_requests=item.summary.total_requests,
                )
            )

    spikes.sort(key=lambda spike: (-spike.ratio, -spike.recent_p95_ms))
    return spikes
