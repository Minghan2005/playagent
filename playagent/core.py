"""Core tracing instrumentation: record decorator, trace context manager, and session context."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
import contextvars
from functools import wraps
import logging
from typing import Any, Callable, Generator, TypeVar, cast

from playagent.models import Session, generate_id, now_utc
from playagent.storage import save_session, update_session

F = TypeVar("F", bound=Callable[..., Any])

_current_session: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "_current_session", default=None
)


def get_current_session_id() -> str | None:
    """Return the active session id from context state, if any."""
    return _current_session.get()


def _new_session(agent_name: str, metadata: dict[str, Any]) -> Session:
    started_at = now_utc()
    return Session(
        id=generate_id("sess"),
        agent_name=agent_name,
        status="running",
        started_at=started_at,
        ended_at=None,
        metadata=metadata,
        error=None,
        classification=None,
    )


def _safe_start_session(agent_name: str, metadata: dict[str, Any]) -> tuple[Session | None, Any | None]:
    session: Session | None = None
    token: Any | None = None
    try:
        session = _new_session(agent_name=agent_name, metadata=metadata)
        save_session(session)
        token = _current_session.set(session.id)
    except Exception as exc:  # noqa: BLE001
        logging.warning("PlayAgent failed to start session instrumentation: %s", exc)
    return session, token


def _safe_finish_session(session: Session | None, status: str, error: str | None = None) -> None:
    if session is None:
        return
    try:
        session.status = status
        session.ended_at = now_utc()
        session.error = error
        update_session(session)
    except Exception as exc:  # noqa: BLE001
        logging.warning("PlayAgent failed to finish session instrumentation: %s", exc)


def _safe_reset_token(token: Any | None) -> None:
    if token is None:
        return
    try:
        _current_session.reset(token)
    except Exception as exc:  # noqa: BLE001
        logging.warning("PlayAgent failed to reset session context: %s", exc)


def record(func: F | None = None, *, name: str | None = None) -> Callable[[F], F] | F:
    """Decorate a function to automatically create and finalize a PlayAgent session."""

    def decorator(target: F) -> F:
        agent_name = name or target.__name__

        if asyncio.iscoroutinefunction(target):

            @wraps(target)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                session, token = _safe_start_session(agent_name=agent_name, metadata=dict(kwargs))
                try:
                    result = await target(*args, **kwargs)
                except Exception as exc:
                    _safe_finish_session(session, status="failed", error=str(exc))
                    _safe_reset_token(token)
                    raise
                _safe_finish_session(session, status="passed", error=None)
                _safe_reset_token(token)
                return result

            return cast(F, async_wrapper)

        @wraps(target)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            session, token = _safe_start_session(agent_name=agent_name, metadata=dict(kwargs))
            try:
                result = target(*args, **kwargs)
            except Exception as exc:
                _safe_finish_session(session, status="failed", error=str(exc))
                _safe_reset_token(token)
                raise
            _safe_finish_session(session, status="passed", error=None)
            _safe_reset_token(token)
            return result

        return cast(F, sync_wrapper)

    if func is None:
        return decorator
    return decorator(func)


@contextmanager
def trace(name: str) -> Generator[str | None, None, None]:
    """Create a traced block with explicit session lifecycle management."""
    session, token = _safe_start_session(agent_name=name, metadata={})
    try:
        yield session.id if session is not None else None
    except Exception as exc:
        _safe_finish_session(session, status="failed", error=str(exc))
        raise
    else:
        _safe_finish_session(session, status="passed", error=None)
    finally:
        _safe_reset_token(token)
