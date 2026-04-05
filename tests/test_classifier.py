"""Tests for failure classifier and goal scoring behavior with mocked LLM calls."""

from __future__ import annotations

import json
import types
from unittest.mock import patch

import pytest

from playagent.classifier import classify_trace, evaluate, score_goal
from playagent.models import Session, ToolCall, TraceEvent
from playagent.storage import get_classification, save_session, save_trace_event


def _session(session_id: str) -> Session:
    return Session(
        id=session_id,
        agent_name="agent",
        status="passed",
        started_at="2026-04-05T09:00:00+00:00",
        ended_at="2026-04-05T09:00:03+00:00",
        metadata={},
        error=None,
        classification=None,
    )


def _event(session_id: str) -> TraceEvent:
    return TraceEvent(
        id=f"evt_{session_id}",
        session_id=session_id,
        turn=1,
        model="gpt-4o",
        provider="openai",
        messages=[{"role": "user", "content": "do task"}],
        response_content="done",
        tool_calls=[ToolCall(name="search", arguments={"query": "x"}, result="ok", call_id=None)],
        prompt_tokens=10,
        completion_tokens=5,
        finish_reason="stop",
        latency_ms=100,
        error=None,
        created_at="2026-04-05T09:00:01+00:00",
    )


def test_fast_path_empty_session(playagent_storage):
    session = _session("sess_empty001")
    save_session(session, db_path=playagent_storage)

    with patch("playagent.classifier._call_openai_json") as llm_call:
        result = classify_trace(session.id)

    assert result.status == "passed"
    assert result.failure_type is None
    assert llm_call.call_count == 0


def test_classifies_hallucination(playagent_storage):
    session = _session("sess_hallucination")
    save_session(session, db_path=playagent_storage)
    save_trace_event(_event(session.id), db_path=playagent_storage)

    with patch(
        "playagent.classifier._call_openai_json",
        return_value={
            "status": "failed",
            "failure_type": "hallucination",
            "confidence": 0.92,
            "explanation": "The agent cited missing evidence.",
        },
    ):
        result = classify_trace(session.id)

    assert result.status == "failed"
    assert result.failure_type == "hallucination"
    assert result.confidence == 0.92


def test_classifies_infinite_loop(playagent_storage):
    session = _session("sess_loop")
    save_session(session, db_path=playagent_storage)
    save_trace_event(_event(session.id), db_path=playagent_storage)

    with patch(
        "playagent.classifier._call_openai_json",
        return_value={
            "status": "failed",
            "failure_type": "infinite_loop",
            "confidence": 0.88,
            "explanation": "Repeated identical tool calls.",
        },
    ):
        result = classify_trace(session.id)

    assert result.status == "failed"
    assert result.failure_type == "infinite_loop"


def test_low_confidence_triggers_second_pass(playagent_storage):
    session = _session("sess_low_conf")
    save_session(session, db_path=playagent_storage)
    save_trace_event(_event(session.id), db_path=playagent_storage)

    side_effect = [
        {
            "status": "failed",
            "failure_type": "wrong_tool",
            "confidence": 0.5,
            "explanation": "low confidence",
        },
        {
            "status": "failed",
            "failure_type": "goal_drift",
            "confidence": 0.82,
            "explanation": "higher confidence",
        },
    ]

    with patch("playagent.classifier._call_openai_json", side_effect=side_effect) as llm_call:
        result = classify_trace(session.id)

    assert llm_call.call_count == 2
    assert result.failure_type == "goal_drift"
    assert result.confidence == 0.82


def test_result_saved_to_storage(playagent_storage):
    session = _session("sess_saved")
    save_session(session, db_path=playagent_storage)
    save_trace_event(_event(session.id), db_path=playagent_storage)

    with patch(
        "playagent.classifier._call_openai_json",
        return_value={
            "status": "failed",
            "failure_type": "context_loss",
            "confidence": 0.8,
            "explanation": "lost context",
        },
    ):
        result = classify_trace(session.id)

    loaded = get_classification(session.id, db_path=playagent_storage)
    assert loaded is not None
    assert loaded.id == result.id
    assert loaded.failure_type == "context_loss"


def test_score_goal_completed(playagent_storage):
    session = _session("sess_goal_done")
    save_session(session, db_path=playagent_storage)
    save_trace_event(_event(session.id), db_path=playagent_storage)

    with patch(
        "playagent.classifier._call_openai_json",
        return_value={
            "completed": True,
            "score": 0.95,
            "partial": False,
            "explanation": "goal achieved",
        },
    ):
        result = score_goal(session.id, "finish task")

    assert result["completed"] is True
    assert result["score"] == 0.95


def test_score_goal_not_completed(playagent_storage):
    session = _session("sess_goal_not_done")
    save_session(session, db_path=playagent_storage)
    save_trace_event(_event(session.id), db_path=playagent_storage)

    with patch(
        "playagent.classifier._call_openai_json",
        return_value={
            "completed": False,
            "score": 0.2,
            "partial": True,
            "explanation": "partial progress",
        },
    ):
        result = score_goal(session.id, "finish task")

    assert result["completed"] is False
    assert result["partial"] is True


def test_evaluate_runs_both():
    with (
        patch("playagent.classifier.classify_trace") as classify_mock,
        patch("playagent.classifier.score_goal") as score_mock,
    ):
        classify_mock.return_value = SimpleClassification(status="passed")
        score_mock.return_value = {
            "completed": True,
            "score": 1.0,
            "partial": False,
            "explanation": "done",
        }

        result = evaluate("sess_eval", "goal")

    classify_mock.assert_called_once_with("sess_eval")
    score_mock.assert_called_once_with("sess_eval", "goal")
    assert "classification" in result
    assert "goal_score" in result


class SimpleClassification:
    def __init__(self, status: str):
        self.status = status

    def __repr__(self) -> str:
        return json.dumps({"status": self.status})


def test_score_goal_empty_events(playagent_storage):
    session = _session("sess_goal_empty")
    save_session(session, db_path=playagent_storage)
    # No events saved

    with patch("playagent.classifier._call_openai_json") as llm_call:
        result = score_goal(session.id, "do something")

    assert result["completed"] is False
    assert result["score"] == 0.0
    assert llm_call.call_count == 0


def test_strip_code_fences_plain_json():
    from playagent.classifier import _strip_code_fences

    raw = '```json\n{"status": "passed"}\n```'
    cleaned = _strip_code_fences(raw)
    assert cleaned == '{"status": "passed"}'


def test_strip_code_fences_no_fence():
    from playagent.classifier import _strip_code_fences

    raw = '{"status": "passed"}'
    assert _strip_code_fences(raw) == raw


def test_strip_code_fences_generic_fence():
    from playagent.classifier import _strip_code_fences

    raw = '```\n{"status": "passed"}\n```'
    cleaned = _strip_code_fences(raw)
    assert cleaned == '{"status": "passed"}'


def test_normalize_invalid_failure_type(playagent_storage):
    """Unknown failure type falls back to context_loss."""
    session = _session("sess_bad_type")
    save_session(session, db_path=playagent_storage)
    save_trace_event(_event(session.id), db_path=playagent_storage)

    with patch(
        "playagent.classifier._call_openai_json",
        return_value={
            "status": "failed",
            "failure_type": "totally_unknown_type",
            "confidence": 0.8,
            "explanation": "something weird",
        },
    ):
        result = classify_trace(session.id)

    assert result.failure_type == "context_loss"


def test_call_openai_json_missing_key(monkeypatch):
    from playagent.classifier import _call_openai_json

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(OSError, match="OPENAI_API_KEY"):
        _call_openai_json("sys", "user", "gpt-4o-mini")


def test_call_openai_json_invalid_json_response(monkeypatch):
    """LLM returns non-JSON — should return low-confidence fallback dict."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

    fake_choice = types.SimpleNamespace(
        message=types.SimpleNamespace(content="this is not json at all")
    )
    fake_response = types.SimpleNamespace(choices=[fake_choice])
    fake_completions = types.SimpleNamespace(create=lambda *a, **kw: fake_response)
    fake_chat = types.SimpleNamespace(completions=fake_completions)
    fake_client = types.SimpleNamespace(chat=fake_chat)

    with patch("openai.OpenAI", return_value=fake_client):
        from playagent.classifier import _call_openai_json

        result = _call_openai_json("sys", "user", "gpt-4o-mini")

    assert result["status"] == "failed"
    assert result["confidence"] == 0.0
    assert result["failure_type"] == "context_loss"
