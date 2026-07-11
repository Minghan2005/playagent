"""Public API surface for PlayAgent."""

from __future__ import annotations

from pathlib import Path


def _maybe_print_welcome() -> None:
    """Print a one-time welcome message and initialize DB on first import."""
    import os

    playagent_dir = Path.home() / ".playagent"
    if playagent_dir.exists() or os.environ.get("PLAYAGENT_NO_WELCOME"):
        return
    try:
        playagent_dir.mkdir(parents=True, exist_ok=True)
        print(  # noqa: T201
            f"PlayAgent v0.1.0 — creating local database at {playagent_dir / 'db.sqlite'}"
        )
        from playagent.storage import get_db_path, init_db

        init_db(get_db_path())
    except Exception:  # noqa: BLE001
        pass  # Never crash on welcome message


_maybe_print_welcome()

from playagent.assertions import (  # noqa: E402
    AssertionFailedError,
    assert_trace,
    contains,
    ends_with,
    equals,
    matches,
    starts_with,
)
from playagent.classifier import classify_trace, evaluate, score_goal  # noqa: E402
from playagent.core import get_current_session_id, record, trace, validate_environment  # noqa: E402
from playagent.models import ClassificationResult, Session, ToolCall, TraceEvent  # noqa: E402

__version__ = "0.1.0"

__all__ = [
    "record",
    "trace",
    "get_current_session_id",
    "validate_environment",
    "assert_trace",
    "contains",
    "starts_with",
    "ends_with",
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
]
