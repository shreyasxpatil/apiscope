# apiscope

Lightweight API observability and latency analytics service for tracking request volume, status codes, and tail latency (`p50`, `p95`, `p99`) across services.

## Planned Stack

- **Backend API**: Python 3.11+, FastAPI, Pydantic v2
- **Storage**: SQLite (local-first event store with windowed aggregations)
- **Dashboard**: React + TypeScript (Vite)

## Project Status

Currently in active initial development:

- [x] Event schemas and latency percentile / summary calculations
- [x] SQLite event repository and time-window queries
- [x] FastAPI ingestion (`POST /v1/events`) and metrics endpoints
- [x] Endpoint breakdown and latency spike detection
- [ ] ASGI middleware helper & traffic simulator
- [ ] Frontend analytics dashboard

## Local Setup

Using [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run pytest
```
