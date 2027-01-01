from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from apiscope.models import RequestEvent
from apiscope.store import EventStore

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.simulate_traffic import build_sample_events  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_http(url: str, timeout_s: float = 25.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status < 500:
                    return
        except Exception as exc:  # pragma: no cover - polling helper
            last_err = exc
        time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for {url}: {last_err}")


@pytest.fixture(scope="module")
def dashboard_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    external_url = os.getenv("APISCOPE_E2E_URL")
    if external_url:
        yield external_url.rstrip("/")
        return

    tmp_dir = tmp_path_factory.mktemp("apiscope-e2e")
    db_path = tmp_dir / "e2e.db"
    now = datetime.now(UTC)
    deterministic_spike = [
        RequestEvent(
            service="orders-api",
            method="GET",
            path="/v1/orders/search",
            status_code=200,
            latency_ms=40.0,
            timestamp=now - timedelta(minutes=30),
        )
        for _ in range(6)
    ] + [
        RequestEvent(
            service="orders-api",
            method="GET",
            path="/v1/orders/search",
            status_code=200,
            latency_ms=900.0,
            timestamp=now - timedelta(minutes=2),
        )
        for _ in range(8)
    ]
    with EventStore(db_path) as store:
        events = [RequestEvent(**item) for item in build_sample_events(120, include_spike=False)]
        store.record_events(events + deterministic_spike)

    backend_port = _free_port()
    frontend_port = _free_port()
    frontend_origin = f"http://127.0.0.1:{frontend_port}"
    backend_origin = f"http://127.0.0.1:{backend_port}"

    backend_env = os.environ.copy()
    backend_env["PYTHONPATH"] = str(ROOT_DIR / "src")
    backend_env["APISCOPE_DB_PATH"] = str(db_path)
    backend_env["APISCOPE_CORS_ORIGINS"] = frontend_origin

    backend_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "apiscope.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(backend_port),
        ],
        cwd=str(ROOT_DIR),
        env=backend_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    npm_bin = shutil.which("npm")
    if npm_bin is None:
        backend_proc.terminate()
        pytest.skip("npm is required to run the Vite dashboard server")

    frontend_env = os.environ.copy()
    frontend_env["VITE_API_BASE_URL"] = backend_origin

    frontend_proc = subprocess.Popen(
        [
            npm_bin,
            "run",
            "dev",
            "--",
            "--host",
            "127.0.0.1",
            "--port",
            str(frontend_port),
            "--strictPort",
        ],
        cwd=str(ROOT_DIR / "frontend"),
        env=frontend_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        _wait_http(f"{backend_origin}/health")
        _wait_http(frontend_origin)
        yield frontend_origin
    finally:
        frontend_proc.terminate()
        backend_proc.terminate()
        frontend_proc.wait(timeout=10)
        backend_proc.wait(timeout=10)


def test_dashboard_renders_metrics_chart_and_filters(dashboard_url: str) -> None:
    console_errors: list[str] = []
    failed_responses: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})

        page.on(
            "console",
            lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
        )
        page.on(
            "response",
            lambda resp: failed_responses.append(f"{resp.status} {resp.url}")
            if resp.status >= 400
            else None,
        )

        page.goto(dashboard_url, wait_until="networkidle")

        assert "apiscope" in page.title()
        assert page.locator("h1").inner_text().strip() == "apiscope"
        assert page.locator(".banner.error").count() == 0

        # Verify KPI cards populated
        requests_card = page.locator(".kpi-grid .card").nth(0).locator(".kpi-value")
        expect(requests_card).not_to_have_text("0")
        total_requests = int(requests_card.inner_text().strip())
        assert total_requests > 0

        # Verify SVG chart renders p50, p95, and p99 polylines
        expect(page.locator("svg.latency-svg polyline")).to_have_count(3)

        # Verify anomaly banner and endpoint table
        alert_banner = page.locator(".banner.alert")
        expect(alert_banner).to_be_visible()
        expect(alert_banner).to_contain_text("/v1/orders/search")
        all_rows = page.locator("tbody tr").count()
        assert all_rows >= 4

        # Filter by orders-api and wait for table + KPI count to update
        service_select = page.locator('select[aria-label="Filter service"]')
        service_select.select_option("orders-api")
        expect(page.locator("tbody tr")).to_have_count(3)

        filtered_requests = int(requests_card.inner_text().strip())
        assert 0 < filtered_requests < total_requests
        filtered_services = [
            cell.inner_text().strip()
            for cell in page.locator("tbody tr td:first-child").all()
        ]
        assert filtered_services == ["orders-api", "orders-api", "orders-api"]

        # Switch back to All services and test time window + Refresh
        service_select.select_option("")
        expect(page.locator("tbody tr")).to_have_count(all_rows)
        expect(requests_card).to_have_text(str(total_requests))

        window_select = page.locator('select[aria-label="Time window"]')
        window_select.select_option("15")
        expect(requests_card).not_to_have_text(str(total_requests))
        assert int(requests_card.inner_text().strip()) < total_requests

        window_select.select_option("60")
        expect(requests_card).to_have_text(str(total_requests))
        page.get_by_role("button", name="Refresh").click()
        expect(page.get_by_role("button", name="Refresh")).to_be_enabled()

        assert page.locator(".banner.error").count() == 0
        browser.close()

    assert console_errors == []
    assert failed_responses == []
