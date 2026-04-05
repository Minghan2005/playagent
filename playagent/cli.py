"""Typer + Rich CLI for viewing traces and aggregate PlayAgent reports."""

from __future__ import annotations

import json
from typing import Any

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from playagent.storage import (
    get_classification,
    get_report_stats,
    get_session,
    get_trace_events,
    list_sessions,
)

SIGNAL_GREEN = "#34d399"
FAIL_RED = "#f87171"
WARN_AMBER = "#fbbf24"
TOOL_CYAN = "#67e8f9"
OFF_WHITE = "#f1f5f9"
MUTED_GRAY = "#6b7280"

cli = typer.Typer(
    help=(
        "PlayAgent CLI - inspect traces, run reports, and check your environment.\n\n"
        "Common workflows:\n\n"
        "  playagent trace view sess_a1b2c3d4  # inspect a trace\n\n"
        "  playagent report --last 50          # pass/fail report\n\n"
        "  playagent doctor                    # check API keys and DB\n"
    )
)
trace_app = typer.Typer(help="Trace inspection commands")
cli.add_typer(trace_app, name="trace")


class CLIState:
    """Runtime global CLI flags."""

    def __init__(self, quiet: bool = False, ci: bool = False) -> None:
        self.quiet = quiet
        self.ci = ci


def _version_callback(value: bool) -> None:
    if value:
        typer.echo("PlayAgent v0.1.0")
        raise typer.Exit()


@cli.callback()
def main(
    ctx: typer.Context,
    quiet: bool = typer.Option(False, "--quiet", help="Suppress Rich formatting."),
    ci: bool = typer.Option(False, "--ci", help="Emit plain text + JSON summary line."),
    version: bool = typer.Option(False, "--version", callback=_version_callback, is_eager=True),
) -> None:
    """Initialize global CLI flags and command context."""
    _ = version
    ctx.obj = CLIState(quiet=quiet, ci=ci)


def _state(ctx: typer.Context) -> CLIState:
    state = ctx.obj
    if isinstance(state, CLIState):
        return state
    return CLIState()


def _status_label(status: str) -> str:
    if status == "passed":
        return f"[{SIGNAL_GREEN}]passed[/{SIGNAL_GREEN}]"
    if status == "failed":
        return f"[{FAIL_RED}]failed[/{FAIL_RED}]"
    return f"[{WARN_AMBER}]{status}[/{WARN_AMBER}]"


def _duration_seconds(started_at: str, ended_at: str | None) -> str:
    if not started_at or not ended_at:
        return "-"
    try:
        from datetime import datetime

        started = datetime.fromisoformat(started_at)
        ended = datetime.fromisoformat(ended_at)
        return f"{(ended - started).total_seconds():.2f}s"
    except Exception:  # noqa: BLE001
        return "-"


def _extract_user_message(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            content = message.get("content", "")
            return str(content)
    return ""


def _render_plain_trace_view(trace_id: str) -> str:
    session = get_session(trace_id)
    events = get_trace_events(trace_id)
    if session is None:
        return f"Trace {trace_id} not found."

    lines = [
        f"Trace: {session.id}",
        f"Agent: {session.agent_name}",
        f"Status: {session.status}",
        f"Started: {session.started_at}",
        f"Duration: {_duration_seconds(session.started_at, session.ended_at)}",
        "",
    ]
    for event in events:
        lines.append(f"Turn {event.turn} | model={event.model} | latency={event.latency_ms}ms")
        lines.append(f"User: {_extract_user_message(event.messages)}")
        lines.append(f"Assistant: {event.response_content}")
        if event.tool_calls:
            for tc in event.tool_calls:
                lines.append(f"  - tool {tc.name} args={json.dumps(tc.arguments)}")
        else:
            lines.append("  - tool calls: []")
        lines.append("")

    classification = get_classification(trace_id)
    if classification is not None:
        lines.append(
            f"Classification: {classification.status} ({classification.failure_type}) "
            f"confidence={classification.confidence:.2f}"
        )
    return "\n".join(lines).rstrip()


@trace_app.command("view")
def trace_view(
    ctx: typer.Context,
    trace_id: str = typer.Argument(
        ...,
        help="Session ID to inspect, e.g. sess_a1b2c3d4. Run 'playagent trace list' to find IDs.",
    ),
) -> None:
    """Show every turn, tool call, and classification result for a single trace session."""
    state = _state(ctx)
    session = get_session(trace_id)
    if session is None:
        typer.echo(f"Trace {trace_id} not found.")
        raise typer.Exit(code=1)

    events = get_trace_events(trace_id)
    classification = get_classification(trace_id)

    if state.quiet or state.ci:
        typer.echo(_render_plain_trace_view(trace_id))
        return

    console = Console()
    summary = Table(show_header=False, box=None)
    summary.add_row("[bold]id[/bold]", session.id)
    summary.add_row("[bold]agent[/bold]", session.agent_name)
    summary.add_row("[bold]started[/bold]", session.started_at)
    summary.add_row(
        "[bold]duration[/bold]", _duration_seconds(session.started_at, session.ended_at)
    )
    summary.add_row("[bold]status[/bold]", _status_label(session.status))
    console.print(Panel(summary, title="Trace Session", border_style=TOOL_CYAN))

    for event in events:
        lines = [
            f"[bold]Model:[/bold] {event.model}",
            f"[bold]Latency:[/bold] {event.latency_ms}ms",
            f"[bold]User:[/bold] {_extract_user_message(event.messages)}",
            f"[bold]Assistant:[/bold] {event.response_content}",
        ]
        if event.tool_calls:
            lines.append("[bold]Tool Calls:[/bold]")
            for tc in event.tool_calls:
                lines.append(
                    f"  [{TOOL_CYAN}]⬡[/{TOOL_CYAN}] "
                    f"[{TOOL_CYAN}]{tc.name}[/{TOOL_CYAN}] args={json.dumps(tc.arguments)}"
                )
        else:
            lines.append("[bold]Tool Calls:[/bold] []")

        console.print(Panel("\n".join(lines), title=f"Turn {event.turn}", border_style=MUTED_GRAY))

    if classification is not None:
        border = SIGNAL_GREEN if classification.status == "passed" else FAIL_RED
        console.print(
            Panel(
                (
                    f"status={classification.status}\n"
                    f"failure_type={classification.failure_type}\n"
                    f"confidence={classification.confidence:.2f}\n"
                    f"explanation={classification.explanation}"
                ),
                title="Classification",
                border_style=border,
            )
        )


@trace_app.command("list")
def trace_list(ctx: typer.Context, last: int = typer.Option(20, "--last", min=1)) -> None:
    """List recent traces."""
    state = _state(ctx)
    sessions = list_sessions(limit=last)

    if state.quiet or state.ci:
        for s in sessions:
            typer.echo(
                f"{s.id}\t{s.agent_name}\t{s.status}\t{s.started_at}\t"
                f"{_duration_seconds(s.started_at, s.ended_at)}"
            )
        return

    table = Table(title="Recent Traces")
    table.add_column("session", style=OFF_WHITE)
    table.add_column("agent", style=OFF_WHITE)
    table.add_column("status")
    table.add_column("started", style=MUTED_GRAY)
    table.add_column("duration", style=OFF_WHITE)

    for s in sessions:
        table.add_row(
            s.id,
            s.agent_name,
            _status_label(s.status),
            s.started_at,
            _duration_seconds(s.started_at, s.ended_at),
        )

    Console().print(table)


@cli.command("report")
def report(
    ctx: typer.Context,
    last: int | None = typer.Option(None, "--last", min=1),
    format: str = typer.Option("table", "--format", help="table or json"),
) -> None:
    """Show aggregate PlayAgent report statistics."""
    state = _state(ctx)
    stats = get_report_stats(limit=last)

    if format.lower() == "json" or state.quiet:
        typer.echo(json.dumps(stats, indent=2))
        if state.ci:
            typer.echo(
                json.dumps(
                    {
                        "passed": stats.get("passed", 0),
                        "failed": stats.get("failed", 0),
                        "total": stats.get("total_sessions", 0),
                    }
                )
            )
        return

    table = Table(title="PlayAgent Report")
    table.add_column("metric", style=MUTED_GRAY)
    table.add_column("value", style=OFF_WHITE)
    table.add_row("total sessions", str(stats.get("total_sessions", 0)))
    table.add_row("passed", f"[{SIGNAL_GREEN}]{stats.get('passed', 0)}[/{SIGNAL_GREEN}]")
    table.add_row("failed", f"[{FAIL_RED}]{stats.get('failed', 0)}[/{FAIL_RED}]")
    table.add_row("avg duration (s)", f"{stats.get('avg_duration_seconds', 0.0):.2f}")

    breakdown = stats.get("failure_type_breakdown", {})
    if isinstance(breakdown, dict) and breakdown:
        for key, value in breakdown.items():
            table.add_row(f"failure::{key}", str(value))

    Console().print(table)

    if state.ci:
        typer.echo(
            json.dumps(
                {
                    "passed": stats.get("passed", 0),
                    "failed": stats.get("failed", 0),
                    "total": stats.get("total_sessions", 0),
                }
            )
        )


@cli.command("doctor")
def doctor(ctx: typer.Context) -> None:
    """Check PlayAgent environment, API keys, and storage connectivity."""
    import os

    from playagent.core import validate_environment
    from playagent.storage import get_db_path, init_db

    state = _state(ctx)

    # Build check list: (label, passed, detail)
    checks: list[tuple[str, bool, str]] = []

    # --- env + writability checks via validate_environment() ---
    warnings = validate_environment()

    openai_ok = not os.environ.get("OPENAI_API_KEY", "") == ""
    checks.append(("OPENAI_API_KEY", openai_ok, "set" if openai_ok else "not set"))

    anthropic_ok = not os.environ.get("ANTHROPIC_API_KEY", "") == ""
    checks.append(("ANTHROPIC_API_KEY", anthropic_ok, "set" if anthropic_ok else "not set"))

    db_env = os.environ.get("PLAYAGENT_DB_PATH", "")
    db_writable = not any("not writable" in w for w in warnings)
    checks.append(
        (
            "PLAYAGENT_DB_PATH",
            db_writable,
            db_env if db_env else "default (~/.playagent/db.sqlite)",
        )
    )

    # --- DB connectivity check ---
    try:
        db_path = get_db_path()
        init_db(db_path)
        checks.append(("database", True, str(db_path)))
    except Exception as exc:  # noqa: BLE001
        checks.append(("database", False, str(exc)))

    all_ok = all(ok for _, ok, _ in checks)

    if state.quiet or state.ci:
        for name, ok, detail in checks:
            status_str = "ok" if ok else "fail"
            typer.echo(f"{status_str}\t{name}\t{detail}")
        if warnings:
            for w in warnings:
                typer.echo(f"warn\t{w}")
        if state.ci:
            typer.echo(json.dumps({"healthy": all_ok}))
        if not all_ok:
            raise typer.Exit(code=1)
        return

    console = Console()
    table = Table(title="PlayAgent Doctor", show_header=True)
    table.add_column("check", style=MUTED_GRAY)
    table.add_column("status")
    table.add_column("detail", style=OFF_WHITE)

    for name, ok, detail in checks:
        status_markup = (
            f"[{SIGNAL_GREEN}]ok[/{SIGNAL_GREEN}]" if ok else f"[{FAIL_RED}]fail[/{FAIL_RED}]"
        )
        table.add_row(name, status_markup, detail)

    console.print(table)

    if all_ok:
        console.print(f"[{SIGNAL_GREEN}]All checks passed.[/{SIGNAL_GREEN}]")
    else:
        msg = f"[{FAIL_RED}]Some checks failed. Fix the issues above and re-run.[/{FAIL_RED}]"
        console.print(msg)
        if warnings:
            for w in warnings:
                console.print(f"  [{WARN_AMBER}]warn:[/{WARN_AMBER}] {w}")
        raise typer.Exit(code=1)


def app() -> None:
    """Console script entrypoint."""
    cli()


if __name__ == "__main__":
    app()
