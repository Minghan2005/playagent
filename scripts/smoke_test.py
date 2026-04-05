"""Smoke test — run after installing PlayAgent to verify the full installation works.

Usage:
    python scripts/smoke_test.py

No external dependencies beyond playagent itself. No real LLM API calls are made.
Exits 0 on success, 1 on any failure.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PASS = "[PASS]"
FAIL = "[FAIL]"
_failures: list[str] = []


def check(label: str, fn) -> bool:
    """Run fn(), print result. Returns True on pass."""
    try:
        fn()
        print(f"  {PASS} {label}")
        return True
    except Exception as exc:
        msg = f"{label}: {exc}"
        print(f"  {FAIL} {msg}")
        _failures.append(msg)
        return False


# ---------------------------------------------------------------------------
# Step 1 — Import all public API symbols
# ---------------------------------------------------------------------------


def _check_imports():
    print("\n[1/5] Checking imports...")

    def do_import():
        import playagent  # noqa: F401
        from playagent import (  # noqa: F401
            AssertionFailedError,
            ClassificationResult,
            Session,
            ToolCall,
            TraceEvent,
            assert_trace,
            classify_trace,
            contains,
            equals,
            evaluate,
            get_current_session_id,
            matches,
            record,
            score_goal,
            starts_with,
            trace,
        )
        from playagent.adapters.anthropic import Anthropic, AsyncAnthropic  # noqa: F401
        from playagent.adapters.openai import AsyncOpenAI, OpenAI  # noqa: F401

    check("all public API symbols import without error", do_import)


# ---------------------------------------------------------------------------
# Step 2 — Create a mock session in storage
# ---------------------------------------------------------------------------


def _check_storage(db_path: Path) -> str:
    """Returns the session ID created."""
    print("\n[2/5] Checking storage...")

    from playagent.models import Session, ToolCall, TraceEvent, generate_id, now_utc
    from playagent.storage import (
        get_session,
        get_trace_events,
        init_db,
        list_sessions,
        save_session,
        save_trace_event,
    )

    session_id: list[str] = []

    def create_session():
        init_db(db_path)
        sid = generate_id("sess")
        session_id.append(sid)
        s = Session(
            id=sid,
            agent_name="smoke_test_agent",
            status="passed",
            started_at=now_utc(),
            ended_at=now_utc(),
            metadata={"smoke": True},
            error=None,
            classification=None,
        )
        save_session(s, db_path=db_path)

    def read_session():
        s = get_session(session_id[0], db_path=db_path)
        assert s is not None, "Session not found after save"
        assert s.agent_name == "smoke_test_agent"
        assert s.metadata == {"smoke": True}

    def save_event():
        evt = TraceEvent(
            id=generate_id("evt"),
            session_id=session_id[0],
            turn=1,
            model="gpt-4o-mini",
            provider="openai",
            messages=[{"role": "user", "content": "Find invoice 123"}],
            response_content="Searching now.",
            tool_calls=[
                ToolCall(
                    name="search", arguments={"query": "invoice 123"}, result="found", call_id=None
                ),
                ToolCall(
                    name="summarize",
                    arguments={"text": "invoice data"},
                    result="summary",
                    call_id=None,
                ),
            ],
            prompt_tokens=10,
            completion_tokens=5,
            finish_reason="tool_calls",
            latency_ms=120,
            error=None,
            created_at=now_utc(),
        )
        save_trace_event(evt, db_path=db_path)

    def read_events():
        events = get_trace_events(session_id[0], db_path=db_path)
        assert len(events) == 1
        assert len(events[0].tool_calls) == 2
        assert events[0].tool_calls[0].name == "search"

    def list_check():
        sessions = list_sessions(db_path=db_path)
        assert len(sessions) >= 1

    check("init_db creates database file", create_session)
    check("get_session retrieves saved session", read_session)
    check("save_trace_event persists event with tool calls", save_event)
    check("get_trace_events returns events in order", read_events)
    check("list_sessions returns sessions", list_check)

    return session_id[0] if session_id else ""


# ---------------------------------------------------------------------------
# Step 3 — Assertion DSL
# ---------------------------------------------------------------------------


def _check_assertions(session_id: str):
    print("\n[3/5] Checking assertion DSL...")

    from playagent.assertions import (
        AssertionFailedError,
        assert_trace,
        contains,
        equals,
        matches,
        starts_with,
    )

    def tool_called_passes():
        assert_trace(session_id).tool_called("search")

    def before_passes():
        assert_trace(session_id).tool_called("search").before("summarize")

    def with_param_contains():
        assert_trace(session_id).tool_called("search").with_param("query", contains("invoice"))

    def with_param_starts_with():
        assert_trace(session_id).tool_called("search").with_param("query", starts_with("invoice"))

    def with_param_equals():
        assert_trace(session_id).tool_called("search").with_param("query", equals("invoice 123"))

    def with_param_matches():
        assert_trace(session_id).tool_called("search").with_param("query", matches(r"invoice \d+"))

    def no_tool_called_passes():
        assert_trace(session_id).no_tool_called("delete")

    def exactly_passes():
        assert_trace(session_id).tool_called("search").exactly(1)

    def tool_called_raises():
        try:
            assert_trace(session_id).tool_called("nonexistent_tool")
            raise AssertionError("Expected AssertionFailedError was not raised")
        except AssertionFailedError:
            pass  # expected

    check("tool_called() passes when tool is present", tool_called_passes)
    check("before() passes in correct order", before_passes)
    check("with_param() + contains() passes", with_param_contains)
    check("with_param() + starts_with() passes", with_param_starts_with)
    check("with_param() + equals() passes", with_param_equals)
    check("with_param() + matches() passes", with_param_matches)
    check("no_tool_called() passes when tool absent", no_tool_called_passes)
    check("exactly(1) passes for single call", exactly_passes)
    check("tool_called() raises AssertionFailedError when absent", tool_called_raises)


# ---------------------------------------------------------------------------
# Step 4 — Classifier with mocked LLM
# ---------------------------------------------------------------------------


def _check_classifier(session_id: str):
    print("\n[4/5] Checking failure classifier (mocked LLM)...")

    from unittest.mock import MagicMock, patch

    mock_response = MagicMock()
    mock_response.choices[0].message.content = json.dumps(
        {
            "status": "passed",
            "failure_type": None,
            "confidence": 0.95,
            "explanation": "Agent completed the task correctly.",
        }
    )

    def classify_with_mock():
        # Set a fake key so the OpenAI client can be instantiated;
        # the actual network call is patched so no real request is made.
        prev = os.environ.get("OPENAI_API_KEY")
        os.environ["OPENAI_API_KEY"] = "smoke-fake-key"
        try:
            with patch(
                "openai.resources.chat.completions.Completions.create", return_value=mock_response
            ):
                from playagent.classifier import classify_trace

                result = classify_trace(session_id)
                assert result.status == "passed"
                assert result.confidence == 0.95
                assert result.failure_type is None
        finally:
            if prev is None:
                os.environ.pop("OPENAI_API_KEY", None)
            else:
                os.environ["OPENAI_API_KEY"] = prev

    def fast_path():
        from playagent.classifier import classify_trace
        from playagent.models import Session, generate_id, now_utc
        from playagent.storage import save_session

        empty_sid = generate_id("sess")
        empty_session = Session(
            id=empty_sid,
            agent_name="empty_agent",
            status="passed",
            started_at=now_utc(),
            ended_at=now_utc(),
            metadata={},
            error=None,
            classification=None,
        )
        save_session(empty_session)
        result = classify_trace(empty_sid)
        assert result.status == "passed", f"Expected passed, got {result.status}"

    check("classify_trace() returns correct result (mocked LLM)", classify_with_mock)
    check("classify_trace() fast path — empty session skips LLM", fast_path)


# ---------------------------------------------------------------------------
# Step 5 — CLI commands via subprocess
# ---------------------------------------------------------------------------


def _check_cli():
    print("\n[5/5] Checking CLI commands...")

    def run(args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "playagent.cli"] + args,
            capture_output=True,
            text=True,
        )

    def version():
        r = run(["--version"])
        assert r.returncode == 0, f"exit {r.returncode}: {r.stderr}"
        assert "0.1.0" in r.stdout, f"version string missing from: {r.stdout!r}"

    def trace_list():
        r = run(["trace", "list"])
        assert r.returncode == 0, f"exit {r.returncode}: {r.stderr}"

    def trace_list_last():
        r = run(["trace", "list", "--last", "5"])
        assert r.returncode == 0, f"exit {r.returncode}: {r.stderr}"

    def report():
        r = run(["report"])
        assert r.returncode == 0, f"exit {r.returncode}: {r.stderr}"

    def report_json():
        r = run(["report", "--format", "json"])
        assert r.returncode == 0, f"exit {r.returncode}: {r.stderr}"
        try:
            json.loads(r.stdout)
        except json.JSONDecodeError:
            raise AssertionError(f"report --format json did not return valid JSON: {r.stdout!r}")

    def doctor():
        r = run(["doctor"])
        # exit code may be 1 if keys are missing — that's valid behaviour
        # we just verify it runs without crashing (no unhandled exception)
        assert r.returncode in (0, 1), f"unexpected exit code {r.returncode}: {r.stderr}"
        assert "OPENAI_API_KEY" in r.stdout or "database" in r.stdout, (
            f"doctor output doesn't look right: {r.stdout!r}"
        )

    check("playagent --version prints 0.1.0", version)
    check("playagent trace list exits 0", trace_list)
    check("playagent trace list --last 5 exits 0", trace_list_last)
    check("playagent report exits 0", report)
    check("playagent report --format json outputs valid JSON", report_json)
    check("playagent doctor runs without crashing", doctor)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    print("PlayAgent v0.1.0 smoke test")
    print("=" * 40)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db_path = Path(tmp) / "smoke.sqlite"
        os.environ["PLAYAGENT_DB_PATH"] = str(db_path)

        _check_imports()
        session_id = _check_storage(db_path)
        if session_id:
            _check_assertions(session_id)
            _check_classifier(session_id)
        else:
            print("\n  [skipped] assertions and classifier — storage setup failed")

        _check_cli()

    print("\n" + "=" * 40)
    if _failures:
        print(f"{FAIL} {len(_failures)} check(s) failed:\n")
        for f in _failures:
            print(f"  - {f}")
        return 1

    print(f"{PASS} PlayAgent v0.1.0 smoke test passed", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
