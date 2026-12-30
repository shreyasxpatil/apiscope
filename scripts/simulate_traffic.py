from __future__ import annotations

import argparse
import json
import random
import urllib.request
from datetime import UTC, datetime, timedelta

_SAMPLE_ROUTES = [
    ("orders-api", "GET", "/v1/orders", 22.0, 0.02),
    ("orders-api", "POST", "/v1/orders", 65.0, 0.04),
    ("orders-api", "GET", "/v1/orders/search", 140.0, 0.08),
    ("auth-api", "POST", "/v1/token", 18.0, 0.01),
    ("billing-api", "POST", "/v1/invoices", 95.0, 0.05),
]


def build_sample_events(count: int, *, include_spike: bool = True) -> list[dict[str, object]]:
    """Generate realistic multi-service request events over the past 45 minutes."""
    now = datetime.now(UTC)
    events: list[dict[str, object]] = []

    for idx in range(count):
        service, method, path, base_latency, err_prob = random.choice(_SAMPLE_ROUTES)
        minutes_ago = random.uniform(0.0, 45.0)
        ts = now - timedelta(minutes=minutes_ago)

        is_recent_spike = include_spike and path == "/v1/orders/search" and minutes_ago < 10.0
        multiplier = random.uniform(3.2, 5.0) if is_recent_spike else random.uniform(0.6, 1.6)
        latency = round(max(1.0, base_latency * multiplier + random.gauss(0, 4.0)), 2)

        roll = random.random()
        if roll < err_prob:
            status_code = random.choice([500, 502, 503])
        elif roll < err_prob + 0.05:
            status_code = random.choice([400, 404])
        else:
            status_code = 201 if method == "POST" else 200

        events.append(
            {
                "service": service,
                "method": method,
                "path": path,
                "status_code": status_code,
                "latency_ms": latency,
                "timestamp": ts.isoformat(),
                "trace_id": f"sim-{idx:05d}",
            }
        )

    return events


def main() -> None:
    parser = argparse.ArgumentParser(description="Send synthetic telemetry to an apiscope server.")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Base apiscope server URL")
    parser.add_argument("--count", type=int, default=120, help="Number of events to generate")
    parser.add_argument("--no-spike", action="store_true", help="Disable recent search spike")
    args = parser.parse_args()

    payload = json.dumps(
        {"events": build_sample_events(args.count, include_spike=not args.no_spike)}
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{args.url.rstrip('/')}/v1/events",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        print(resp.read().decode("utf-8"))


if __name__ == "__main__":
    main()
