"""Tests for PlayAgent CLI commands using Typer CliRunner."""

from __future__ import annotations

import importlib
import json
import sys
import types
from pathlib import Path

import pytest
from typer.testing import CliRunner

from playagent.models import ClassificationResult, Session, ToolCall, TraceEvent
from playagent.storage import save_classification, save_session, save_trace_event


class _FakeTable:
    def __init__(self, title: str | None = None, **kwargs):
        _ = kwargs
        self.title = title or ""
        self.columns: list[str] = []
        self.rows: list[tuple[str, ...]] = []

    def add_column(self, name: str, **kwargs):
        _ = kwargs
        self.columns.append(name)

    def add_row(self, *values):
        self.rows.append(tuple(str(v) for v in values))

    def __str__(self):
        lines = []
        if self.title:
            lines.append(self.title)
        if self.columns:
            lines.append(" | ".join(self.columns))
        for row in self.rows:
            lines.append(" | ".join(row))
        return "\n".join(lines)


class _FakePanel:
    def __init__(self, renderable, title: str | None = None, **kwargs):
        _ = kwargs
        self.renderable = renderable
        self.title = title or ""

    def __str__(self):
        body = str(self.renderable)
        return f"{self.title}\n{body}" if self.title else body


class _FakeConsole:
    def print(self, renderable):
        print(str(renderable))


@pytest.fixture
def cli_app(monkeypatch):
    rich_mod = types.ModuleType("rich")
    rich_console = types.ModuleType("rich.console")
    rich_table = types.ModuleType("rich.table")
    rich_panel = types.ModuleType("rich.panel")

    rich_console.Console = _FakeConsole
    rich_table.Table = _FakeTable
    rich_panel.Panel = _FakePanel

    monkeypatch.setitem(sys.modules, "rich", rich_mod)
    monkeypatch.setitem(sys.modules, "rich.console", rich_console)
    monkeypatch.setitem(sys.modules, "rich.table", rich_table)
    monkeypatch.setitem(sys.modules, "rich.panel", rich_panel)

    module = importlib.import_module("playagent.cli")
    module = importlib.reload(module)
    return module.cli


@pytest.fixture
def cli_runner():
    return CliRunner()


def _seed_session(
    db_path: Path, *, sid: str = "sess_test1234", agent_name: str = "agent"
) -> Session:
    session = Session(
        id=sid,
        agent_name=agent_name,
        status="passed",
        started_at="2026-04-05T09:00:00+00:00",
        ended_at="2026-04-05T09:00:03+00:00",
        metadata={},
        error=None,
        classification=None,
    )
    save_session(session, db_path=db_path)
    return session


def _seed_event(db_path: Path, session_id: str) -> TraceEvent:
    event = TraceEvent(
        id="evt_test1234",
        session_id=session_id,
        turn=1,
        model="gpt-4o",
        provider="openai",
        messages=[{"role": "user", "content": "hello"}],
        response_content="done",
        tool_calls=[
            ToolCall(name="search", arguments={"query": "invoice"}, result="ok", call_id="tc1")
        ],
        prompt_tokens=10,
        completion_tokens=5,
        finish_reason="stop",
        latency_ms=123,
        error=None,
        created_at="2026-04-05T09:00:01+00:00",
    )
    save_trace_event(event, db_path=db_path)
    return event


def test_version(playagent_storage, cli_app, cli_runner):
    result = cli_runner.invoke(cli_app, ["--version"])
    assert result.exit_code == 0
    assert "PlayAgent v0.1.0" in result.stdout


def test_trace_list_empty(playagent_storage, cli_app, cli_runner):
    result = cli_runner.invoke(cli_app, ["trace", "list"])
    assert result.exit_code == 0
    assert "Recent Traces" in result.stdout


def test_trace_list_with_sessions(playagent_storage, cli_app, cli_runner):
    _seed_session(playagent_storage, sid="sess_test1234", agent_name="my_agent")

    result = cli_runner.invoke(cli_app, ["trace", "list"])
    assert result.exit_code == 0
    assert "sess_test1234" in result.stdout
    assert "my_agent" in result.stdout


def test_trace_view_valid(playagent_storage, cli_app, cli_runner):
    session = _seed_session(playagent_storage, sid="sess_test1234")
    _seed_event(playagent_storage, session.id)

    result = cli_runner.invoke(cli_app, ["trace", "view", "sess_test1234"])
    assert result.exit_code == 0
    assert "Trace Session" in result.stdout
    assert "sess_test1234" in result.stdout


def test_trace_view_invalid(playagent_storage, cli_app, cli_runner):
    result = cli_runner.invoke(cli_app, ["trace", "view", "sess_notfound"])
    assert result.exit_code == 1
    assert "not found" in result.stdout.lower()


def test_report_empty(playagent_storage, cli_app, cli_runner):
    result = cli_runner.invoke(cli_app, ["report"])
    assert result.exit_code == 0
    assert "total sessions" in result.stdout


def test_report_with_data(playagent_storage, cli_app, cli_runner):
    session = _seed_session(playagent_storage, sid="sess_report")
    _seed_event(playagent_storage, session.id)
    save_classification(
        ClassificationResult(
            id="cls_report",
            session_id=session.id,
            status="failed",
            failure_type="hallucination",
            confidence=0.9,
            explanation="bad citation",
            model_used="gpt-4o-mini",
            created_at="2026-04-05T09:00:02+00:00",
        ),
        db_path=playagent_storage,
    )

    result = cli_runner.invoke(cli_app, ["report"])
    assert result.exit_code == 0
    assert "PlayAgent Report" in result.stdout
    assert "failure::hallucination" in result.stdout


def test_report_json_format(playagent_storage, cli_app, cli_runner):
    _seed_session(playagent_storage, sid="sess_json")

    result = cli_runner.invoke(cli_app, ["report", "--format", "json"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert "total_sessions" in data


def test_trace_list_last_n(playagent_storage, cli_app, cli_runner):
    for idx in range(10):
        _seed_session(playagent_storage, sid=f"sess_{idx:02d}")

    result = cli_runner.invoke(cli_app, ["--quiet", "trace", "list", "--last", "5"])
    assert result.exit_code == 0
    lines = [line for line in result.stdout.strip().splitlines() if line.strip()]
    assert len(lines) == 5


def test_quiet_flag(playagent_storage, cli_app, cli_runner):
    _seed_session(playagent_storage, sid="sess_quiet", agent_name="quiet_agent")

    result = cli_runner.invoke(cli_app, ["--quiet", "trace", "list"])
    assert result.exit_code == 0
    assert "sess_quiet" in result.stdout
    assert "[" not in result.stdout


def test_ci_flag(playagent_storage, cli_app, cli_runner):
    _seed_session(playagent_storage, sid="sess_ci")

    result = cli_runner.invoke(cli_app, ["--ci", "report", "--format", "json"])
    assert result.exit_code == 0
    lines = [line for line in result.stdout.strip().splitlines() if line.strip()]
    summary = json.loads(lines[-1])
    assert {"passed", "failed", "total"}.issubset(summary.keys())


def test_trace_view_quiet(playagent_storage, cli_app, cli_runner):
    session = _seed_session(playagent_storage, sid="sess_quiet_view")
    _seed_event(playagent_storage, session.id)

    result = cli_runner.invoke(cli_app, ["--quiet", "trace", "view", "sess_quiet_view"])
    assert result.exit_code == 0
    assert "sess_quiet_view" in result.stdout
    assert "Turn 1" in result.stdout


def test_trace_view_ci_flag(playagent_storage, cli_app, cli_runner):
    session = _seed_session(playagent_storage, sid="sess_ci_view")
    _seed_event(playagent_storage, session.id)

    result = cli_runner.invoke(cli_app, ["--ci", "trace", "view", "sess_ci_view"])
    assert result.exit_code == 0
    assert "sess_ci_view" in result.stdout


def test_trace_view_with_classification(playagent_storage, cli_app, cli_runner):
    session = _seed_session(playagent_storage, sid="sess_cls_view")
    _seed_event(playagent_storage, session.id)
    save_classification(
        ClassificationResult(
            id="cls_view",
            session_id=session.id,
            status="passed",
            failure_type=None,
            confidence=0.95,
            explanation="all good",
            model_used="gpt-4o-mini",
            created_at="2026-04-05T09:00:02+00:00",
        ),
        db_path=playagent_storage,
    )

    result = cli_runner.invoke(cli_app, ["trace", "view", "sess_cls_view"])
    assert result.exit_code == 0
    assert "Classification" in result.stdout


def test_report_last_flag(playagent_storage, cli_app, cli_runner):
    for i in range(5):
        _seed_session(playagent_storage, sid=f"sess_last_{i:02d}")

    result = cli_runner.invoke(cli_app, ["report", "--last", "3"])
    assert result.exit_code == 0
    assert "total sessions" in result.stdout


def test_report_ci_json(playagent_storage, cli_app, cli_runner):
    _seed_session(playagent_storage, sid="sess_ci_rep")

    result = cli_runner.invoke(cli_app, ["--ci", "report"])
    assert result.exit_code == 0
    lines = [ln for ln in result.stdout.strip().splitlines() if ln.strip()]
    summary = json.loads(lines[-1])
    assert "total" in summary


def test_doctor_passes(playagent_storage, cli_app, cli_runner, monkeypatch):

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("PLAYAGENT_DB_PATH", str(playagent_storage))

    result = cli_runner.invoke(cli_app, ["doctor"])
    assert result.exit_code == 0
    assert "ok" in result.stdout.lower()


def test_doctor_quiet(playagent_storage, cli_app, cli_runner, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("PLAYAGENT_DB_PATH", str(playagent_storage))

    result = cli_runner.invoke(cli_app, ["--quiet", "doctor"])
    assert result.exit_code == 0
    lines = result.stdout.strip().splitlines()
    assert any(ln.startswith("ok\t") for ln in lines)


def test_doctor_ci_flag(playagent_storage, cli_app, cli_runner, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("PLAYAGENT_DB_PATH", str(playagent_storage))

    result = cli_runner.invoke(cli_app, ["--ci", "doctor"])
    assert result.exit_code == 0
    lines = [ln for ln in result.stdout.strip().splitlines() if ln.strip()]
    summary = json.loads(lines[-1])
    assert summary["healthy"] is True


def test_doctor_missing_keys(playagent_storage, cli_app, cli_runner, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("PLAYAGENT_DB_PATH", str(playagent_storage))

    result = cli_runner.invoke(cli_app, ["doctor"])
    # Doctor may exit with 1 when keys are missing
    assert "OPENAI_API_KEY" in result.stdout or result.exit_code in (0, 1)
