"""Tests for assertion DSL behavior and error semantics."""

from __future__ import annotations

import pytest

from playagent.assertions import (
    AssertionFailedError,
    assert_trace,
    contains,
    ends_with,
    equals,
    matches,
    starts_with,
)
from playagent.models import Session
from playagent.storage import save_session


def test_tool_called_passes_when_present(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search")


def test_tool_called_raises_when_absent(playagent_storage, sample_trace_event):
    with pytest.raises(AssertionFailedError):
        assert_trace(sample_trace_event.session_id).tool_called("missing")


def test_no_tool_called_passes_when_absent(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).no_tool_called("delete")


def test_no_tool_called_raises_when_present(playagent_storage, sample_trace_event):
    with pytest.raises(AssertionFailedError):
        assert_trace(sample_trace_event.session_id).no_tool_called("search")


def test_before_passes_correct_order(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search").before("summarize")


def test_before_raises_wrong_order(playagent_storage, sample_trace_event):
    with pytest.raises(AssertionFailedError):
        assert_trace(sample_trace_event.session_id).tool_called("summarize").before("search")


def test_with_param_contains_passes(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search").with_param(
        "query", contains("invoice")
    )


def test_with_param_contains_fails(playagent_storage, sample_trace_event):
    with pytest.raises(AssertionFailedError):
        assert_trace(sample_trace_event.session_id).tool_called("search").with_param(
            "query", contains("weather")
        )


def test_with_param_starts_with(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search").with_param(
        "query", starts_with("invoice")
    )


def test_with_param_ends_with_passes(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search").with_param(
        "query", ends_with("123")
    )


def test_with_param_ends_with_fails_with_expected_and_actual(playagent_storage, sample_trace_event):
    with pytest.raises(AssertionFailedError) as err:
        assert_trace(sample_trace_event.session_id).tool_called("search").with_param(
            "query", ends_with("456")
        )

    message = str(err.value)
    assert "end with '456'" in message
    assert "'invoice 123'" in message


def test_with_param_matches_regex(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search").with_param(
        "query", matches(r"invoice\s+123")
    )


def test_with_param_equals(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search").with_param(
        "query", equals("invoice 123")
    )


def test_exactly_correct_count(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search").exactly(1)


def test_exactly_wrong_count(playagent_storage, sample_trace_event):
    with pytest.raises(AssertionFailedError):
        assert_trace(sample_trace_event.session_id).tool_called("search").exactly(2)


def test_chain_combined_assertions(playagent_storage, sample_trace_event):
    assert_trace(sample_trace_event.session_id).tool_called("search").before(
        "summarize"
    ).with_param("query", contains("invoice")).exactly(1)


def test_assertion_error_message_contains_tool_name(playagent_storage, sample_trace_event):
    with pytest.raises(AssertionFailedError) as err:
        assert_trace(sample_trace_event.session_id).tool_called("missing_tool")
    assert "missing_tool" in str(err.value)


def test_assertion_error_message_contains_session_id(playagent_storage, sample_trace_event):
    with pytest.raises(AssertionFailedError) as err:
        assert_trace(sample_trace_event.session_id).tool_called("missing_tool")
    assert sample_trace_event.session_id in str(err.value)


def test_assertion_error_is_not_assertion_error():
    assert not issubclass(AssertionFailedError, AssertionError)


def test_empty_session_raises_on_tool_called(playagent_storage):
    session = Session(
        id="sess_empty_assert",
        agent_name="empty",
        status="passed",
        started_at="2026-04-05T09:00:00+00:00",
        ended_at="2026-04-05T09:00:01+00:00",
        metadata={},
        error=None,
        classification=None,
    )
    save_session(session, db_path=playagent_storage)

    with pytest.raises(AssertionFailedError):
        assert_trace(session.id).tool_called("search")
