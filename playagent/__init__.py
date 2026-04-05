"""Public API surface for PlayAgent."""

from playagent.assertions import (
    AssertionFailedError,
    assert_trace,
    contains,
    equals,
    matches,
    starts_with,
)
from playagent.classifier import classify_trace, evaluate, score_goal
from playagent.core import get_current_session_id, record, trace
from playagent.models import ClassificationResult, Session, ToolCall, TraceEvent

__version__ = "0.1.0"

__all__ = [
    "record",
    "trace",
    "get_current_session_id",
    "assert_trace",
    "contains",
    "starts_with",
    "matches",
    "equals",
    "AssertionFailedError",
    "classify_trace",
    "score_goal",
    "evaluate",
    "Session",
    "TraceEvent",
    "ToolCall",
    "ClassificationResult",
    "__version__",
]
