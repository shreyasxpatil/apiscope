from __future__ import annotations

import sqlite3
import threading
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from apiscope.models import RequestEvent

_ISO_UTC_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS request_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    service TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    timestamp_utc TEXT NOT NULL,
    trace_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_request_events_ts
    ON request_events (timestamp_utc);

CREATE INDEX IF NOT EXISTS idx_request_events_service_ts
    ON request_events (service, timestamp_utc);
"""


def _format_utc(value: datetime) -> str:
    utc_dt = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return utc_dt.strftime(_ISO_UTC_FORMAT)


def _parse_utc(raw: str) -> datetime:
    return datetime.strptime(raw, _ISO_UTC_FORMAT).replace(tzinfo=UTC)


class EventStore:
    """SQLite-backed store for HTTP request telemetry events."""

    def __init__(self, db_path: str | Path = "apiscope.db") -> None:
        self._db_path = str(db_path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if self._db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> EventStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def record_events(self, events: Sequence[RequestEvent]) -> int:
        if not events:
            return 0

        rows = [
            (
                event.service,
                event.method,
                event.path,
                event.status_code,
                event.latency_ms,
                _format_utc(event.timestamp),
                event.trace_id,
            )
            for event in events
        ]

        with self._lock, self._conn:
            self._conn.executemany(
                """
                INSERT INTO request_events (
                    service, method, path, status_code, latency_ms, timestamp_utc, trace_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def list_events(
        self,
        *,
        service: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = 5000,
    ) -> list[RequestEvent]:
        clauses: list[str] = []
        params: list[object] = []

        if service is not None:
            clauses.append("service = ?")
            params.append(service.strip())
        if since is not None:
            clauses.append("timestamp_utc >= ?")
            params.append(_format_utc(since))
        if until is not None:
            clauses.append("timestamp_utc <= ?")
            params.append(_format_utc(until))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit_sql = "LIMIT ?" if limit is not None else ""
        if limit is not None:
            params.append(limit)

        query = f"""
            SELECT service, method, path, status_code, latency_ms, timestamp_utc, trace_id
            FROM request_events
            {where_sql}
            ORDER BY timestamp_utc ASC, id ASC
            {limit_sql}
        """

        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [
            RequestEvent(
                service=row["service"],
                method=row["method"],
                path=row["path"],
                status_code=row["status_code"],
                latency_ms=row["latency_ms"],
                timestamp=_parse_utc(row["timestamp_utc"]),
                trace_id=row["trace_id"],
            )
            for row in rows
        ]

    def list_services(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT service FROM request_events ORDER BY service ASC"
            ).fetchall()
        return [str(row["service"]) for row in rows]

    def count_events(self, *, service: str | None = None) -> int:
        with self._lock:
            if service is None:
                row = self._conn.execute("SELECT COUNT(*) AS cnt FROM request_events").fetchone()
            else:
                row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM request_events WHERE service = ?",
                    (service.strip(),),
                ).fetchone()
        return int(row["cnt"]) if row is not None else 0
