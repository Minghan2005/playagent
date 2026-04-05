"""Tests for SQLite storage operations and JSON round-tripping."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from playagent.models import ClassificationResult, Session, ToolCall, TraceEvent
from playagent.storage import (
    get_classification,
    get_session,
    get_trace_events,
    init_db,
    list_sessions,
    save_classification,
    save_session,
    save_trace_event,
)


def _session(session_id: str, started: str, status: str = "passed") -> Session:
    return Session(
        id=session_id,
        agent_name="agent",
        status=status,
        started_at=started,
        ended_at="2026-04-05T10:00:00+00:00",
        metadata={"k": "v"},
        error=None,
        classification=None,
    )


def _trace_event(event_id: str, session_id: str, turn: int = 1) -> TraceEvent:
    return TraceEvent(
        id=event_id,
        session_id=session_id,
        turn=turn,
        model="gpt-4o",
        provider="openai",
        messages=[{"role": "user", "content": "hello"}],
        response_content="ok",
        tool_calls=[
            ToolCall(name="search", arguments={"query": "invoice"}, result="found", call_id="tc_1"),
            ToolCall(name="summarize", arguments={"text": "..."}, result="done", call_id="tc_2"),
        ],
        prompt_tokens=10,
        completion_tokens=5,
        finish_reason="stop",
        latency_ms=100,
        error=None,
        created_at="2026-04-05T09:00:01+00:00",
    )


def test_init_db_creates_file(playagent_storage: Path):
    init_db(playagent_storage)
    assert playagent_storage.exists()


def test_save_and_get_session(playagent_storage: Path):
    session = _session("sess_a", "2026-04-05T09:00:00+00:00")
    save_session(session, db_path=playagent_storage)

    loaded = get_session("sess_a", db_path=playagent_storage)
    assert loaded is not None
    assert loaded.id == session.id
    assert loaded.agent_name == session.agent_name


def test_save_and_get_trace_events(playagent_storage: Path):
    save_session(_session("sess_trace", "2026-04-05T09:00:00+00:00"), db_path=playagent_storage)
    save_trace_event(_trace_event("evt_trace", "sess_trace", turn=1), db_path=playagent_storage)

    events = get_trace_events("sess_trace", db_path=playagent_storage)
    assert len(events) == 1
    assert events[0].tool_calls[0].name == "search"


def test_list_sessions_returns_recent_first(playagent_storage: Path):
    older = _session("sess_old", "2026-04-05T08:00:00+00:00")
    newer = _session("sess_new", "2026-04-05T09:00:00+00:00")
    save_session(older, db_path=playagent_storage)
    save_session(newer, db_path=playagent_storage)

    sessions = list_sessions(limit=10, db_path=playagent_storage)
    assert sessions[0].id == "sess_new"
    assert sessions[1].id == "sess_old"


def test_save_classification_and_retrieve(playagent_storage: Path):
    save_session(_session("sess_cls", "2026-04-05T09:00:00+00:00"), db_path=playagent_storage)
    result = ClassificationResult(
        id="cls_001",
        session_id="sess_cls",
        status="failed",
        failure_type="hallucination",
        confidence=0.91,
        explanation="Bad citation",
        model_used="gpt-4o-mini",
        created_at="2026-04-05T09:00:02+00:00",
    )
    save_classification(result, db_path=playagent_storage)

    loaded = get_classification("sess_cls", db_path=playagent_storage)
    assert loaded is not None
    assert loaded.id == "cls_001"
    assert loaded.failure_type == "hallucination"


def test_storage_failure_does_not_raise(playagent_storage: Path):
    session = _session("sess_fail", "2026-04-05T09:00:00+00:00")

    with patch("playagent.storage.sqlite3.connect", side_effect=RuntimeError("db down")):
        init_db(playagent_storage)
        save_session(session, db_path=playagent_storage)
        assert get_session("sess_fail", db_path=playagent_storage) is None


def test_json_roundtrip_for_metadata(playagent_storage: Path):
    session = Session(
        id="sess_meta",
        agent_name="agent",
        status="passed",
        started_at="2026-04-05T09:00:00+00:00",
        ended_at="2026-04-05T09:01:00+00:00",
        metadata={"nested": {"a": 1}, "items": [1, 2, 3]},
        error=None,
        classification=None,
    )
    save_session(session, db_path=playagent_storage)
    loaded = get_session("sess_meta", db_path=playagent_storage)
    assert loaded is not None
    assert loaded.metadata == {"nested": {"a": 1}, "items": [1, 2, 3]}


def test_json_roundtrip_for_tool_calls(playagent_storage: Path):
    save_session(_session("sess_tools", "2026-04-05T09:00:00+00:00"), db_path=playagent_storage)
    event = _trace_event("evt_tools", "sess_tools")
    save_trace_event(event, db_path=playagent_storage)

    loaded = get_trace_events("sess_tools", db_path=playagent_storage)
    assert len(loaded) == 1
    assert len(loaded[0].tool_calls) == 2
    assert loaded[0].tool_calls[0].arguments == {"query": "invoice"}
    assert loaded[0].tool_calls[1].call_id == "tc_2"
