# apiscope

Lightweight API observability and latency analytics service for tracking request volume, error rates, tail latency (`p50`, `p95`, `p99`), and per-endpoint regressions across services.

## Architecture

- **Ingestion & API (`src/apiscope/app.py`)**: FastAPI service accepting telemetry batches and serving windowed summary, time-series, and anomaly endpoints.
- **Metrics & Anomaly Engine (`src/apiscope/metrics.py`, `src/apiscope/analytics.py`)**: Linear percentile interpolation, endpoint breakdowns, fixed-width UTC bucketing, and baseline-vs-recent `p95` spike detection.
- **Storage (`src/apiscope/store.py`)**: SQLite event repository configured with WAL mode and indexed time-window queries.
- **ASGI Middleware (`src/apiscope/middleware.py`)**: Pure ASGI middleware for recording latency, status codes, and `x-trace-id` / `x-request-id` headers from any FastAPI or Starlette service.
- **Dashboard (`frontend/`)**: React + TypeScript UI for filtering by service/window, inspecting percentile trends, and flagging active latency regressions.

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Service health and stored event count |
| `POST` | `/v1/events` | Ingest a batch of request telemetry events |
| `GET` | `/v1/services` | List distinct reporting services |
| `GET` | `/v1/metrics/summary` | Request volume, 5xx error rate, `p50`/`p95`/`p99` latency |
| `GET` | `/v1/metrics/endpoints` | Per-endpoint breakdown sorted by volume and `p95` |
| `GET` | `/v1/metrics/timeseries` | Chronological fixed-width UTC metric buckets |
| `GET` | `/v1/anomalies` | Endpoints whose recent `p95` exceeds baseline threshold |

## Quickstart

### 1. Start the Backend API

```bash
uv sync
uv run uvicorn apiscope.app:app --reload
```

### 2. Seed Sample Traffic (Optional)

```bash
uv run python scripts/simulate_traffic.py --url http://127.0.0.1:8000 --count 150
```

### 3. Start the Dashboard

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/v1` and `/health` requests to `http://127.0.0.1:8000`.

### 4. Instrument an Existing FastAPI App

```python
from fastapi import FastAPI
from apiscope.middleware import ApiScopeMiddleware, make_store_sink
from apiscope.store import EventStore

app = FastAPI()
store = EventStore("telemetry.db")
app.add_middleware(ApiScopeMiddleware, service="orders-api", sink=make_store_sink(store))
```

## Verification

```bash
uv run ruff check .
uv run pytest -v
cd frontend && npm run build
```

To run the full-stack Playwright browser test:

```bash
uv run --group e2e playwright install chromium
uv run --group e2e pytest e2e -v
```

## Roadmap

- [x] Event schemas and latency percentile / summary calculations
- [x] SQLite event repository and time-window queries
- [x] FastAPI ingestion (`POST /v1/events`) and metrics endpoints
- [x] Endpoint breakdown and latency spike detection
- [x] ASGI middleware helper & traffic simulator
- [x] Frontend analytics dashboard
- [x] CI checks, container setup, and documentation
