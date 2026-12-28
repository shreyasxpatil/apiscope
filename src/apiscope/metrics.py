from __future__ import annotations

from collections.abc import Iterable, Sequence

from apiscope.models import RequestEvent, WindowSummary


def compute_percentile(sorted_values: Sequence[float], pct: float) -> float:
    """Compute a linearly interpolated percentile from pre-sorted values."""
    if not 0.0 <= pct <= 100.0:
        raise ValueError("pct must be between 0 and 100")

    count = len(sorted_values)
    if count == 0:
        return 0.0
    if count == 1:
        return float(sorted_values[0])

    rank = (count - 1) * (pct / 100.0)
    low_idx = int(rank)
    high_idx = min(low_idx + 1, count - 1)
    fraction = rank - low_idx

    low_val = sorted_values[low_idx]
    high_val = sorted_values[high_idx]
    return low_val + (high_val - low_val) * fraction


def summarize_events(
    events: Iterable[RequestEvent],
    *,
    error_status_min: int = 500,
) -> WindowSummary:
    """Aggregate request count, error rate, and latency percentiles."""
    if not 100 <= error_status_min <= 599:
        raise ValueError("error_status_min must be a valid HTTP status code (100-599)")

    latencies: list[float] = []
    error_count = 0

    for event in events:
        latencies.append(event.latency_ms)
        if event.status_code >= error_status_min:
            error_count += 1

    total = len(latencies)
    if total == 0:
        return WindowSummary(
            total_requests=0,
            error_count=0,
            error_rate=0.0,
            avg_latency_ms=0.0,
            p50_ms=0.0,
            p95_ms=0.0,
            p99_ms=0.0,
        )

    latencies.sort()
    avg_latency = sum(latencies) / total

    return WindowSummary(
        total_requests=total,
        error_count=error_count,
        error_rate=round(error_count / total, 4),
        avg_latency_ms=round(avg_latency, 2),
        p50_ms=round(compute_percentile(latencies, 50.0), 2),
        p95_ms=round(compute_percentile(latencies, 95.0), 2),
        p99_ms=round(compute_percentile(latencies, 99.0), 2),
    )
