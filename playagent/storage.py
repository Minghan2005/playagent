"""SQLite storage layer for PlayAgent sessions, trace events, and classifications."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from pathlib import Path
from typing import Any

from playagent.models import ClassificationResult, Session, ToolCall, TraceEvent


def get_db_path() -> Path:
    """Resolve the SQLite database path from env or default location."""
    raw = os.getenv("PLAYAGENT_DB_PATH")
    db_path = Path(raw).expanduser() if raw else (Path.home() / ".playagent" / "db.sqlite")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def init_db(db_path: Path) -> None:
    """Create required tables and indexes if they do not already exist."""
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id              TEXT PRIMARY KEY,
                    agent_name      TEXT NOT NULL,
                    status          TEXT NOT NULL DEFAULT 'running',
                    started_at      TEXT NOT NULL,
                    ended_at        TEXT,
                    metadata        TEXT NOT NULL DEFAULT '{}',
                    error           TEXT,
                    classification  TEXT,
                    created_at      TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status)")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_created_at ON sessions(created_at)"
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trace_events (
                    id                  TEXT PRIMARY KEY,
                    session_id          TEXT NOT NULL,
                    turn                INTEGER NOT NULL,
                    model               TEXT NOT NULL,
                    provider            TEXT NOT NULL,
                    messages            TEXT NOT NULL DEFAULT '[]',
                    response_content    TEXT NOT NULL DEFAULT '',
                    tool_calls          TEXT NOT NULL DEFAULT '[]',
                    prompt_tokens       INTEGER NOT NULL DEFAULT 0,
                    completion_tokens   INTEGER NOT NULL DEFAULT 0,
                    finish_reason       TEXT NOT NULL DEFAULT 'stop',
                    latency_ms          INTEGER NOT NULL DEFAULT 0,
                    error               TEXT,
                    created_at          TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_trace_events_session_id ON trace_events(session_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_trace_events_turn ON trace_events(session_id, turn)"
            )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS classifications (
                    id              TEXT PRIMARY KEY,
                    session_id      TEXT NOT NULL,
                    status          TEXT NOT NULL,
                    failure_type    TEXT,
                    confidence      REAL NOT NULL DEFAULT 0.0,
                    explanation     TEXT NOT NULL DEFAULT '',
                    model_used      TEXT NOT NULL,
                    created_at      TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_classifications_session_id"
                " ON classifications(session_id)"
            )
            conn.commit()
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to initialize database at %s: %s", db_path, exc)


def get_connection(db_path: Path | None = None) -> sqlite3.Connection | None:
    """Get a new SQLite connection, ensuring schema exists first."""
    try:
        resolved = db_path if db_path is not None else get_db_path()
        init_db(resolved)
        conn = sqlite3.connect(resolved)
        conn.row_factory = sqlite3.Row
        return conn
    except Exception as exc:  # noqa: BLE001
        # Scenario: DB file is corrupted, permissions are wrong, or the path is on a read-only FS.
        resolved_path = db_path if db_path is not None else get_db_path()
        logging.warning(
            "Could not open PlayAgent database at %s. "
            "Check file permissions or delete it to reset. Error: %s",
            resolved_path,
            exc,
        )
        return None


def _session_from_row(row: sqlite3.Row) -> Session:
    return Session(
        id=row["id"],
        agent_name=row["agent_name"],
        status=row["status"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
        metadata=json.loads(row["metadata"]),
        error=row["error"],
        classification=row["classification"],
    )


def _trace_event_from_row(row: sqlite3.Row) -> TraceEvent:
    tool_calls_payload = json.loads(row["tool_calls"])
    tool_calls = [
        ToolCall(
            name=tc["name"],
            arguments=tc["arguments"],
            result=tc.get("result"),
            call_id=tc.get("call_id"),
        )
        for tc in tool_calls_payload
    ]
    return TraceEvent(
        id=row["id"],
        session_id=row["session_id"],
        turn=row["turn"],
        model=row["model"],
        provider=row["provider"],
        messages=json.loads(row["messages"]),
        response_content=row["response_content"],
        tool_calls=tool_calls,
        prompt_tokens=row["prompt_tokens"],
        completion_tokens=row["completion_tokens"],
        finish_reason=row["finish_reason"],
        latency_ms=row["latency_ms"],
        error=row["error"],
        created_at=row["created_at"],
    )


def _classification_from_row(row: sqlite3.Row) -> ClassificationResult:
    return ClassificationResult(
        id=row["id"],
        session_id=row["session_id"],
        status=row["status"],
        failure_type=row["failure_type"],
        confidence=row["confidence"],
        explanation=row["explanation"],
        model_used=row["model_used"],
        created_at=row["created_at"],
    )


def save_session(session: Session, db_path: Path | None = None) -> None:
    """Insert a session row."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return
        with conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    id, agent_name, status, started_at, ended_at,
                    metadata, error, classification, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session.id,
                    session.agent_name,
                    session.status,
                    session.started_at,
                    session.ended_at,
                    json.dumps(session.metadata),
                    session.error,
                    session.classification,
                    session.started_at,
                ),
            )
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to save session %s: %s", session.id, exc)
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def update_session(session: Session, db_path: Path | None = None) -> None:
    """Update an existing session row."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return
        with conn:
            conn.execute(
                """
                UPDATE sessions
                SET agent_name = ?,
                    status = ?,
                    started_at = ?,
                    ended_at = ?,
                    metadata = ?,
                    error = ?,
                    classification = ?
                WHERE id = ?
                """,
                (
                    session.agent_name,
                    session.status,
                    session.started_at,
                    session.ended_at,
                    json.dumps(session.metadata),
                    session.error,
                    session.classification,
                    session.id,
                ),
            )
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to update session %s: %s", session.id, exc)
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def get_session(session_id: str, db_path: Path | None = None) -> Session | None:
    """Fetch a single session by id."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return None
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            return None
        return _session_from_row(row)
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to fetch session %s: %s", session_id, exc)
        return None
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def list_sessions(limit: int = 50, db_path: Path | None = None) -> list[Session]:
    """List sessions ordered by creation time descending."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return []
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [_session_from_row(row) for row in rows]
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to list sessions: %s", exc)
        return []
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def save_trace_event(event: TraceEvent, db_path: Path | None = None) -> None:
    """Insert a trace event row."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return
        tool_calls_json = json.dumps(
            [
                {
                    "name": tc.name,
                    "arguments": tc.arguments,
                    "result": tc.result,
                    "call_id": tc.call_id,
                }
                for tc in event.tool_calls
            ]
        )
        with conn:
            conn.execute(
                """
                INSERT INTO trace_events (
                    id, session_id, turn, model, provider, messages, response_content,
                    tool_calls, prompt_tokens, completion_tokens, finish_reason,
                    latency_ms, error, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.id,
                    event.session_id,
                    event.turn,
                    event.model,
                    event.provider,
                    json.dumps(event.messages),
                    event.response_content,
                    tool_calls_json,
                    event.prompt_tokens,
                    event.completion_tokens,
                    event.finish_reason,
                    event.latency_ms,
                    event.error,
                    event.created_at,
                ),
            )
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to save trace event %s: %s", event.id, exc)
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def get_trace_events(session_id: str, db_path: Path | None = None) -> list[TraceEvent]:
    """Fetch all trace events for a session ordered by ascending turn."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return []
        rows = conn.execute(
            "SELECT * FROM trace_events WHERE session_id = ? ORDER BY turn ASC",
            (session_id,),
        ).fetchall()
        return [_trace_event_from_row(row) for row in rows]
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to fetch trace events for %s: %s", session_id, exc)
        return []
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def get_turn_count(session_id: str, db_path: Path | None = None) -> int:
    """Return the number of trace events for a session."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return 0
        row = conn.execute(
            "SELECT COUNT(*) AS count FROM trace_events WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return int(row["count"]) if row is not None else 0
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to get turn count for %s: %s", session_id, exc)
        return 0
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def save_classification(result: ClassificationResult, db_path: Path | None = None) -> None:
    """Insert a classification row and link it to the session."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return
        with conn:
            conn.execute(
                """
                INSERT INTO classifications (
                    id, session_id, status, failure_type,
                    confidence, explanation, model_used, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.id,
                    result.session_id,
                    result.status,
                    result.failure_type,
                    result.confidence,
                    result.explanation,
                    result.model_used,
                    result.created_at,
                ),
            )
            conn.execute(
                "UPDATE sessions SET classification = ? WHERE id = ?",
                (result.id, result.session_id),
            )
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to save classification %s: %s", result.id, exc)
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def get_classification(session_id: str, db_path: Path | None = None) -> ClassificationResult | None:
    """Fetch latest classification for a session."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return None
        row = conn.execute(
            "SELECT * FROM classifications WHERE session_id = ? ORDER BY created_at DESC LIMIT 1",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        return _classification_from_row(row)
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to fetch classification for %s: %s", session_id, exc)
        return None
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()


def get_report_stats(limit: int | None = None, db_path: Path | None = None) -> dict[str, Any]:
    """Return aggregate report stats for sessions and classifications."""
    try:
        conn = get_connection(db_path)
        if conn is None:
            return {
                "total_sessions": 0,
                "passed": 0,
                "failed": 0,
                "failure_type_breakdown": {},
                "avg_duration_seconds": 0.0,
            }

        if limit is None:
            total_sessions = int(
                conn.execute("SELECT COUNT(*) AS count FROM sessions").fetchone()["count"]
            )
            status_rows = conn.execute(
                "SELECT status, COUNT(*) AS count FROM sessions GROUP BY status"
            ).fetchall()
            avg_duration_row = conn.execute(
                """
                SELECT AVG((julianday(ended_at) - julianday(started_at)) * 86400) AS avg_duration
                FROM sessions
                WHERE ended_at IS NOT NULL
                """
            ).fetchone()
            failure_rows = conn.execute(
                """
                SELECT failure_type, COUNT(*) AS count
                FROM classifications
                WHERE failure_type IS NOT NULL
                GROUP BY failure_type
                ORDER BY count DESC
                """
            ).fetchall()
        else:
            total_sessions = int(
                conn.execute(
                    "SELECT COUNT(*) AS count FROM "
                    "(SELECT id FROM sessions ORDER BY created_at DESC LIMIT ?)",
                    (limit,),
                ).fetchone()["count"]
            )
            status_rows = conn.execute(
                """
                SELECT s.status, COUNT(*) AS count
                FROM (
                    SELECT id, status FROM sessions ORDER BY created_at DESC LIMIT ?
                ) AS s
                GROUP BY s.status
                """,
                (limit,),
            ).fetchall()
            avg_duration_row = conn.execute(
                """
                SELECT AVG(
                    (julianday(s.ended_at) - julianday(s.started_at)) * 86400
                ) AS avg_duration
                FROM (
                    SELECT started_at, ended_at
                    FROM sessions
                    WHERE ended_at IS NOT NULL
                    ORDER BY created_at DESC
                    LIMIT ?
                ) AS s
                """,
                (limit,),
            ).fetchone()
            failure_rows = conn.execute(
                """
                SELECT c.failure_type, COUNT(*) AS count
                FROM classifications AS c
                WHERE c.failure_type IS NOT NULL
                  AND c.session_id IN (
                      SELECT id FROM sessions ORDER BY created_at DESC LIMIT ?
                  )
                GROUP BY c.failure_type
                ORDER BY count DESC
                """,
                (limit,),
            ).fetchall()

        status_counts = {row["status"]: int(row["count"]) for row in status_rows}
        failure_counts = {row["failure_type"]: int(row["count"]) for row in failure_rows}
        avg_duration = float(avg_duration_row["avg_duration"] or 0.0)

        return {
            "total_sessions": total_sessions,
            "passed": status_counts.get("passed", 0),
            "failed": status_counts.get("failed", 0),
            "failure_type_breakdown": failure_counts,
            "avg_duration_seconds": avg_duration,
        }
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to compute report stats: %s", exc)
        return {
            "total_sessions": 0,
            "passed": 0,
            "failed": 0,
            "failure_type_breakdown": {},
            "avg_duration_seconds": 0.0,
        }
    finally:
        if "conn" in locals() and conn is not None:
            conn.close()
