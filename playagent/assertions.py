"""Tool-call assertion DSL for validating PlayAgent traces."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from playagent.models import ToolCall
from playagent.storage import get_session, get_trace_events


class AssertionFailedError(Exception):
    """Raised when a trace assertion fails."""


class Matcher:
    """Simple matcher object used by with_param assertions."""

    def __init__(self, description: str, predicate: Callable[[Any], bool]) -> None:
        self.description = description
        self._predicate = predicate

    def match(self, value: Any) -> bool:
        """Return True if the value satisfies this matcher."""
        return self._predicate(value)


def contains(substring: str) -> Matcher:
    """Create matcher that checks substring containment in str(value)."""
    return Matcher(
        description=f"contain {substring!r}",
        predicate=lambda value: substring in str(value),
    )


def starts_with(prefix: str) -> Matcher:
    """Create matcher that checks prefix in str(value)."""
    return Matcher(
        description=f"start with {prefix!r}",
        predicate=lambda value: str(value).startswith(prefix),
    )


def matches(pattern: str) -> Matcher:
    """Create matcher that checks regex search against str(value)."""
    return Matcher(
        description=f"match regex {pattern!r}",
        predicate=lambda value: re.search(pattern, str(value)) is not None,
    )


def equals(value: Any) -> Matcher:
    """Create matcher that checks exact equality."""
    return Matcher(
        description=f"equal {value!r}",
        predicate=lambda actual: actual == value,
    )


class AssertionChain:
    """Fluent assertion chain for trace-level tool call checks."""

    def __init__(self, trace_id: str) -> None:
        self.trace_id = trace_id
        # Scenario: user passes a session ID that was never recorded or was already deleted.
        if get_session(trace_id) is None:
            raise AssertionFailedError(
                f"Session '{trace_id}' not found. "
                f"Run 'playagent trace list' to see available sessions."
            )
        self.events = get_trace_events(trace_id)
        self._tool_calls: list[tuple[ToolCall, int]] = []
        for event in self.events:
            for tool_call in event.tool_calls:
                self._tool_calls.append((tool_call, event.turn))
        self._last_tool_name: str | None = None

    def _tool_occurrences(self, tool_name: str) -> list[tuple[ToolCall, int]]:
        return [
            (tool_call, turn) for tool_call, turn in self._tool_calls if tool_call.name == tool_name
        ]

    def _first_tool_position(self, tool_name: str) -> int | None:
        for idx, (tool_call, _turn) in enumerate(self._tool_calls):
            if tool_call.name == tool_name:
                return idx
        return None

    def _require_last_tool(self) -> str:
        if self._last_tool_name is None:
            raise AssertionFailedError(
                f"Expected a previously referenced tool for chained assertion, "
                f"but none was set in session {self.trace_id}."
            )
        return self._last_tool_name

    def tool_called(self, tool_name: str) -> AssertionChain:
        """Assert that a tool was called at least once."""
        occurrences = self._tool_occurrences(tool_name)
        if not occurrences:
            if not self._tool_calls:
                raise AssertionFailedError(
                    f"Expected tool '{tool_name}' to be called, but no tool calls were made "
                    f"in session {self.trace_id}."
                )
            available = ", ".join(sorted({call.name for call, _ in self._tool_calls}))
            raise AssertionFailedError(
                f"Expected tool '{tool_name}' to be called, but found tools [{available}] "
                f"in session {self.trace_id}."
            )
        self._last_tool_name = tool_name
        return self

    def no_tool_called(self, tool_name: str) -> AssertionChain:
        """Assert that a tool was never called."""
        occurrences = self._tool_occurrences(tool_name)
        if occurrences:
            turns = ", ".join(str(turn) for _, turn in occurrences)
            raise AssertionFailedError(
                f"Expected tool '{tool_name}' to never be called, but it was called at turn(s) "
                f"{turns} in session {self.trace_id}."
            )
        return self

    def before(self, other_tool: str) -> AssertionChain:
        """Assert that the last referenced tool occurs before another tool."""
        first_tool = self._require_last_tool()
        first_occurrences = self._tool_occurrences(first_tool)
        other_occurrences = self._tool_occurrences(other_tool)

        if not first_occurrences:
            raise AssertionFailedError(
                f"Expected tool '{first_tool}' to be called before '{other_tool}', "
                f"but '{first_tool}' was never called in session {self.trace_id}."
            )
        if not other_occurrences:
            raise AssertionFailedError(
                f"Expected tool '{first_tool}' to be called before '{other_tool}', "
                f"but '{other_tool}' was never called in session {self.trace_id}."
            )

        first_turn = first_occurrences[0][1]
        other_turn = other_occurrences[0][1]
        first_pos = self._first_tool_position(first_tool)
        other_pos = self._first_tool_position(other_tool)
        if first_pos is None or other_pos is None:
            raise AssertionFailedError(
                f"Expected tool '{first_tool}' to be called before '{other_tool}', "
                f"but call ordering could not be determined in session {self.trace_id}."
            )

        if first_pos >= other_pos:
            raise AssertionFailedError(
                f"Expected tool '{first_tool}' to be called before '{other_tool}', "
                f"but '{first_tool}' was called at turn {first_turn} and '{other_tool}' "
                f"was called at turn {other_turn} in session {self.trace_id}."
            )
        return self

    def with_param(self, param_name: str, matcher: Matcher) -> AssertionChain:
        """Assert that the last referenced tool includes a param matching a matcher."""
        tool_name = self._require_last_tool()
        occurrences = self._tool_occurrences(tool_name)
        if not occurrences:
            raise AssertionFailedError(
                f"Expected tool '{tool_name}' to be called with param '{param_name}', "
                f"but '{tool_name}' was never called in session {self.trace_id}."
            )

        tool_call, _turn = occurrences[0]
        actual_value = tool_call.arguments.get(param_name)
        if not matcher.match(actual_value):
            raise AssertionFailedError(
                f"Expected tool '{tool_name}' param '{param_name}' to {matcher.description}, "
                f"but got: {actual_value!r} in session {self.trace_id}."
            )
        return self

    def exactly(self, n: int) -> AssertionChain:
        """Assert exact call count for the last referenced tool."""
        tool_name = self._require_last_tool()
        occurrences = self._tool_occurrences(tool_name)
        actual = len(occurrences)
        if actual != n:
            raise AssertionFailedError(
                f"Expected tool '{tool_name}' to be called exactly {n} time(s), "
                f"but found {actual} in session {self.trace_id}."
            )
        return self

    def at_least(self, n: int) -> AssertionChain:
        """Assert minimum call count for the last referenced tool."""
        tool_name = self._require_last_tool()
        occurrences = self._tool_occurrences(tool_name)
        actual = len(occurrences)
        if actual < n:
            raise AssertionFailedError(
                f"Expected tool '{tool_name}' to be called at least {n} time(s), "
                f"but found {actual} in session {self.trace_id}."
            )
        return self

    def at_most(self, n: int) -> AssertionChain:
        """Assert maximum call count for the last referenced tool."""
        tool_name = self._require_last_tool()
        occurrences = self._tool_occurrences(tool_name)
        actual = len(occurrences)
        if actual > n:
            raise AssertionFailedError(
                f"Expected tool '{tool_name}' to be called at most {n} time(s), "
                f"but found {actual} in session {self.trace_id}."
            )
        return self


def assert_trace(trace_id: str) -> AssertionChain:
    """Create an assertion chain for a trace/session id."""
    return AssertionChain(trace_id)
