"""End-to-end integration tests — require real API keys, skipped by default.

Run with:
    pytest tests/test_integration.py -v -m integration
"""

from __future__ import annotations

import os

import pytest
from dotenv import load_dotenv
from typer.testing import CliRunner

# Load .env before any client is instantiated so API keys are available.
load_dotenv()

from playagent.assertions import AssertionFailedError, assert_trace  # noqa: E402
from playagent.classifier import classify_trace  # noqa: E402
from playagent.cli import cli  # noqa: E402
from playagent.core import get_current_session_id, record  # noqa: E402
from playagent.storage import get_trace_events  # noqa: E402

# ---------------------------------------------------------------------------
# Skip markers
# ---------------------------------------------------------------------------

_needs_openai = pytest.mark.skipif(
    not os.environ.get("OPENAI_API_KEY"),
    reason="OPENAI_API_KEY not set",
)
_needs_anthropic = pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY"),
    reason="ANTHROPIC_API_KEY not set",
)

# ---------------------------------------------------------------------------
# Shared tool definitions
# ---------------------------------------------------------------------------

_WEATHER_TOOL_OPENAI = {
    "type": "function",
    "function": {
        "name": "search",
        "description": "Search for real-time information such as weather.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
            },
            "required": ["query"],
        },
    },
}

_WEATHER_TOOL_ANTHROPIC = {
    "name": "search",
    "description": "Search for real-time information such as weather.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query"},
        },
        "required": ["query"],
    },
}

_MOCK_TOOL_RESULT = "The weather in Lagos is 32°C, sunny with light breeze."

# ---------------------------------------------------------------------------
# Agent helpers
# ---------------------------------------------------------------------------


def _run_openai_agent(prompt: str, use_tools: bool = True) -> str:
    """Run a single-turn OpenAI agent, handling one round of tool calls."""
    from playagent.adapters.openai import OpenAI

    client = OpenAI()
    tools = [_WEATHER_TOOL_OPENAI] if use_tools else []

    messages: list[dict] = [{"role": "user", "content": prompt}]
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages,
        tools=tools or None,
        tool_choice="auto" if tools else None,
    )

    choice = response.choices[0]
    if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
        messages.append(choice.message)
        for tc in choice.message.tool_calls:
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": _MOCK_TOOL_RESULT,
                }
            )
        final = client.chat.completions.create(model="gpt-4o-mini", messages=messages)
        return final.choices[0].message.content or ""

    return choice.message.content or ""


def _run_anthropic_agent(prompt: str, use_tools: bool = True) -> str:
    """Run a single-turn Anthropic agent, handling one round of tool use."""
    from playagent.adapters.anthropic import Anthropic

    client = Anthropic()
    tools = [_WEATHER_TOOL_ANTHROPIC] if use_tools else []

    kwargs: dict = dict(
        model="claude-haiku-4-5-20251001",
        max_tokens=512,
        messages=[{"role": "user", "content": prompt}],
    )
    if tools:
        kwargs["tools"] = tools

    response = client.messages.create(**kwargs)

    tool_use_blocks = [b for b in response.content if b.type == "tool_use"]
    if tool_use_blocks:
        follow_up_messages: list[dict] = [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": response.content},
            {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": b.id, "content": _MOCK_TOOL_RESULT}
                    for b in tool_use_blocks
                ],
            },
        ]
        final = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=512,
            messages=follow_up_messages,
            tools=tools,
        )
        text_blocks = [b for b in final.content if b.type == "text"]
        return text_blocks[0].text if text_blocks else ""

    text_blocks = [b for b in response.content if b.type == "text"]
    return text_blocks[0].text if text_blocks else ""


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.integration
@_needs_openai
def test_full_pipeline(playagent_storage):
    """Full pipeline: @record → OpenAI adapter → assert_trace → classify_trace → CLI."""
    session_id: list[str] = []

    @record
    def run_agent(user_input: str) -> str:
        session_id.append(get_current_session_id())
        return _run_openai_agent(user_input)

    result = run_agent("Search for the weather in Lagos and summarize it")
    assert isinstance(result, str) and len(result) > 0

    sid = session_id[0]
    assert sid is not None and sid.startswith("sess_")

    events = get_trace_events(sid)
    assert len(events) >= 1

    assert_trace(sid).tool_called("search")

    classification = classify_trace(sid)
    assert classification.status in ("passed", "failed")
    assert 0.0 <= classification.confidence <= 1.0

    runner = CliRunner()

    result_view = runner.invoke(cli, ["trace", "view", sid])
    assert result_view.exit_code == 0, result_view.output
    assert sid in result_view.output

    result_report = runner.invoke(cli, ["report"])
    assert result_report.exit_code == 0, result_report.output


@pytest.mark.integration
@_needs_anthropic
def test_anthropic_full_pipeline(playagent_storage):
    """Full pipeline: @record → Anthropic adapter → assert_trace → classify_trace → CLI."""
    session_id: list[str] = []

    @record
    def run_agent(user_input: str) -> str:
        session_id.append(get_current_session_id())
        return _run_anthropic_agent(user_input)

    result = run_agent("Search for the weather in Lagos and summarize it")
    assert isinstance(result, str) and len(result) > 0

    sid = session_id[0]
    assert sid is not None and sid.startswith("sess_")

    events = get_trace_events(sid)
    assert len(events) >= 1, "Expected at least one TraceEvent to be saved"

    assert_trace(sid).tool_called("search")

    classification = classify_trace(sid)
    assert classification.status in ("passed", "failed")
    assert 0.0 <= classification.confidence <= 1.0

    runner = CliRunner()

    result_view = runner.invoke(cli, ["trace", "view", sid])
    assert result_view.exit_code == 0, result_view.output
    assert sid in result_view.output

    result_report = runner.invoke(cli, ["report"])
    assert result_report.exit_code == 0, result_report.output


@pytest.mark.integration
@_needs_anthropic
def test_assertion_failure_is_caught(playagent_storage):
    """Agent that never calls 'search' — assert_trace must raise AssertionFailedError."""
    session_id: list[str] = []

    @record
    def run_agent(user_input: str) -> str:
        session_id.append(get_current_session_id())
        # No tools defined — model cannot call search
        return _run_anthropic_agent(user_input, use_tools=False)

    run_agent("What is 2 + 2?")

    sid = session_id[0]
    assert sid is not None

    with pytest.raises(AssertionFailedError) as exc_info:
        assert_trace(sid).tool_called("search")

    error_message = str(exc_info.value)
    assert "search" in error_message, f"Expected 'search' in error: {error_message}"
    assert sid in error_message, f"Expected session ID in error: {error_message}"
