"""SQLite request log for the local retrieval protocol."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rag.config import PROJECT_ROOT

DEFAULT_DB_PATH = PROJECT_ROOT / ".rag_data" / "query_logs.sqlite"

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS query_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    query TEXT,
    track TEXT,
    capability TEXT,
    chunks_json TEXT,
    answer TEXT,
    latency_ms REAL,
    error TEXT
)
"""


def get_db_path() -> Path:
    raw = os.getenv("RAG_QUERY_LOG_DB", "").strip()
    if raw:
        path = Path(raw).expanduser()
        return path if path.is_absolute() else PROJECT_ROOT / path
    return DEFAULT_DB_PATH


def init_db(path: Path | None = None) -> Path:
    db_path = path or get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(_CREATE_SQL)
        conn.commit()
    return db_path


def _connect(path: Path | None = None) -> sqlite3.Connection:
    db_path = init_db(path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _chunks_without_text(chunks: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for chunk in chunks or []:
        cleaned.append({key: value for key, value in chunk.items() if key != "text"})
    return cleaned


def log_query(
    *,
    endpoint: str,
    query: str | None,
    track: str | None = None,
    capability: str | None = None,
    chunks: list[dict[str, Any]] | None = None,
    answer: str | None = None,
    latency_ms: float | None = None,
    error: str | None = None,
    path: Path | None = None,
) -> int:
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = json.dumps(_chunks_without_text(chunks), ensure_ascii=False)
    with _connect(path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO query_logs (
                created_at, endpoint, query, track, capability,
                chunks_json, answer, latency_ms, error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                endpoint,
                query,
                track,
                capability,
                payload,
                answer,
                latency_ms,
                error,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def list_logs(*, limit: int = 20, path: Path | None = None) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 200))
    with _connect(path) as conn:
        rows = conn.execute(
            """
            SELECT id, created_at, endpoint, query, track, capability,
                   chunks_json, answer, latency_ms, error
            FROM query_logs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        try:
            chunks = json.loads(row["chunks_json"] or "[]")
        except json.JSONDecodeError:
            chunks = []
        items.append(
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "endpoint": row["endpoint"],
                "query": row["query"],
                "track": row["track"],
                "capability": row["capability"],
                "chunks": chunks,
                "answer": row["answer"],
                "latency_ms": row["latency_ms"],
                "error": row["error"],
            }
        )
    return items
