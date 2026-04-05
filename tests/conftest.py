"""Pytest fixtures for isolated PlayAgent storage and sample trace data."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from playagent.models import Session, ToolCall, TraceEvent
from playagent.storage import init_db, save_session, save_trace_event


@pytest.fixture
def playagent_storage(tmp_path: Path):
    """Provide an isolated sqlite DB path configured via PLAYAGENT_DB_PATH."""
    db_path = tmp_path / "test.sqlite"
    previous = os.environ.get("PLAYAGENT_DB_PATH")
    os.environ["PLAYAGENT_DB_PATH"] = str(db_path)
    init_db(db_path)
    yield db_path
    if previous is None:
        os.environ.pop("PLAYAGENT_DB_PATH", None)
    else:
        os.environ["PLAYAGENT_DB_PATH"] = previous


@pytest.fixture
def playagent_trace(playagent_storage: Path):
    """Return trace context manager for tests using isolated storage."""
    _ = playagent_storage
    from playagent.core import trace

    return trace


@pytest.fixture
def sample_session(playagent_storage: Path) -> Session:
    """Create and persist a sample passed session."""
    session = Session(
        id="sess_sample001",
        agent_name="sample_agent",
        status="passed",
        started_at="2026-04-05T09:00:00+00:00",
        ended_at="2026-04-05T09:00:02+00:00",
        metadata={"source": "fixture"},
        error=None,
        classification=None,
    )
    save_session(session, db_path=playagent_storage)
    return session


@pytest.fixture
def sample_trace_event(playagent_storage: Path, sample_session: Session) -> TraceEvent:
    """Create and persist a sample trace event with two tool calls."""
    event = TraceEvent(
        id="evt_sample001",
        session_id=sample_session.id,
        turn=1,
        model="gpt-4o",
        provider="openai",
        messages=[{"role": "user", "content": "Find invoice 123"}],
        response_content="Found invoice details.",
        tool_calls=[
            ToolCall(
                name="search", arguments={"query": "invoice 123"}, result="found", call_id="tc_1"
            ),
            ToolCall(
                name="summarize",
                arguments={"text": "invoice 123 data"},
                result="summary",
                call_id="tc_2",
            ),
        ],
        prompt_tokens=12,
        completion_tokens=8,
        finish_reason="stop",
        latency_ms=150,
        error=None,
        created_at="2026-04-05T09:00:01+00:00",
    )
    save_trace_event(event, db_path=playagent_storage)
    return event
