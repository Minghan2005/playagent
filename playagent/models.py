"""Core data models and shared helpers for PlayAgent traces and classifications."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import secrets
from typing import Any


def generate_id(prefix: str) -> str:
    """Generate a short prefixed identifier."""
    return f"{prefix}_{secrets.token_hex(4)}"


def now_utc() -> str:
    """Return the current UTC timestamp as an ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class Session:
    """Represents one complete agent run."""

    id: str
    agent_name: str
    status: str
    started_at: str
    ended_at: str | None
    metadata: dict[str, Any]
    error: str | None
    classification: str | None

    def __repr__(self) -> str:
        """Return a compact debug representation."""
        return f"Session(id={self.id!r}, status={self.status!r}, agent_name={self.agent_name!r})"


@dataclass(slots=True)
class ToolCall:
    """Represents one tool call embedded in a trace event."""

    name: str
    arguments: dict[str, Any]
    result: str | None
    call_id: str | None

    def __repr__(self) -> str:
        """Return a compact debug representation."""
        return f"ToolCall(name={self.name!r}, call_id={self.call_id!r})"


@dataclass(slots=True)
class TraceEvent:
    """Represents one LLM API call within a session."""

    id: str
    session_id: str
    turn: int
    model: str
    provider: str
    messages: list[dict[str, Any]]
    response_content: str
    tool_calls: list[ToolCall]
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str
    latency_ms: int
    error: str | None
    created_at: str

    def __repr__(self) -> str:
        """Return a compact debug representation."""
        return (
            f"TraceEvent(id={self.id!r}, session_id={self.session_id!r}, "
            f"turn={self.turn!r}, model={self.model!r})"
        )


@dataclass(slots=True)
class ClassificationResult:
    """Represents classifier output for a session."""

    id: str
    session_id: str
    status: str
    failure_type: str | None
    confidence: float
    explanation: str
    model_used: str
    created_at: str

    def __repr__(self) -> str:
        """Return a compact debug representation."""
        return (
            f"ClassificationResult(id={self.id!r}, status={self.status!r}, "
            f"failure_type={self.failure_type!r})"
        )
