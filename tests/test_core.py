"""Tests for core instrumentation behavior (`@record`, `trace`, and session context)."""

from __future__ import annotations

import pytest

from playagent.core import get_current_session_id, record, validate_environment
from playagent.storage import get_session, list_sessions


def test_record_decorator_sync(playagent_storage):
    @record
    def agent(value: str) -> str:
        return f"processed:{value}"

    result = agent("hello")
    assert result == "processed:hello"


def test_record_decorator_async(playagent_storage):
    import asyncio

    @record
    async def agent(value: str) -> str:
        return f"processed:{value}"

    result = asyncio.run(agent("hello"))
    assert result == "processed:hello"


def test_record_sets_session_id(playagent_storage):
    seen = {}

    @record
    def agent() -> str:
        sid = get_current_session_id()
        seen["sid"] = sid
        return "ok"

    assert agent() == "ok"
    assert seen["sid"] is not None
    assert seen["sid"].startswith("sess_")


def test_record_clears_session_id(playagent_storage):
    @record
    def agent() -> str:
        return "ok"

    assert agent() == "ok"
    assert get_current_session_id() is None


def test_record_exception_reraises(playagent_storage):
    @record
    def broken() -> None:
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        broken()


def test_record_exception_marks_failed(playagent_storage):
    @record
    def broken() -> None:
        raise RuntimeError("fail")

    with pytest.raises(RuntimeError):
        broken()

    sessions = list_sessions(limit=1, db_path=playagent_storage)
    assert sessions
    assert sessions[0].status == "failed"
    assert sessions[0].error == "fail"


def test_trace_context_manager(playagent_storage, playagent_trace):
    with playagent_trace(name="ctx_agent") as sid:
        assert sid is not None
        assert sid.startswith("sess_")

    saved = get_session(sid, db_path=playagent_storage)
    assert saved is not None
    assert saved.status == "passed"


def test_trace_exception(playagent_storage, playagent_trace):
    sid = None
    with pytest.raises(ValueError, match="ctx error"):
        with playagent_trace(name="ctx_agent") as trace_id:
            sid = trace_id
            raise ValueError("ctx error")

    assert sid is not None
    saved = get_session(sid, db_path=playagent_storage)
    assert saved is not None
    assert saved.status == "failed"
    assert saved.error == "ctx error"


def test_record_custom_name(playagent_storage):
    @record(name="custom_agent")
    def agent() -> str:
        return "ok"

    assert agent() == "ok"
    sessions = list_sessions(limit=1, db_path=playagent_storage)
    assert sessions
    assert sessions[0].agent_name == "custom_agent"


def test_validate_environment_all_set(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("PLAYAGENT_DB_PATH", str(tmp_path / "db.sqlite"))

    warnings = validate_environment()
    assert warnings == []


def test_validate_environment_missing_keys(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("PLAYAGENT_DB_PATH", str(tmp_path / "db.sqlite"))

    warnings = validate_environment()
    assert any("OPENAI_API_KEY" in w for w in warnings)
    assert any("ANTHROPIC_API_KEY" in w for w in warnings)


def test_validate_environment_returns_list(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")

    result = validate_environment()
    assert isinstance(result, list)


def test_record_async_exception(playagent_storage):
    import asyncio

    @record
    async def broken() -> None:
        raise ValueError("async boom")

    with pytest.raises(ValueError, match="async boom"):
        asyncio.run(broken())

    sessions = list_sessions(limit=1, db_path=playagent_storage)
    assert sessions
    assert sessions[0].status == "failed"
