# PlayAgent — Build Context
> This file is pasted at the start of every Claude Code session. It gives Claude Code full product context so it makes correct decisions without guessing.

---

## What PlayAgent is

PlayAgent is a Python SDK for testing AI agents. It instruments agent functions, captures every LLM call and tool call as a structured trace, provides a fluent assertion DSL to validate agent behavior, and classifies failures automatically using an LLM-as-judge approach.

It is a developer tool — local-first, terminal-native, no external service required for the core SDK.

---

## What we are building right now

**v0.1.0 — the MVP.** Five features only:

1. Agent instrumentation (`@record` decorator and `trace()` context manager)
2. OpenAI and Anthropic drop-in adapters
3. Tool-call assertion DSL
4. Failure taxonomy classifier
5. CLI with Rich output

Nothing else. No web dashboard. No cloud. No auth. No API. Local SQLite only.

---

## The product name

- Always: **PlayAgent** — capital P, capital A, one word
- Package name on PyPI: `playagent`
- Import: `import playagent`
- CLI command: `playagent`

---

## Repository

- GitHub: https://github.com/emartai/playagent
- Private repo, single `main` branch
- All code lives in the `playagent/` package directory

---

## Target user

A Python developer building AI agents with OpenAI or Anthropic APIs. They use LangChain, CrewAI, or raw API calls. They run pytest for unit tests. They use GitHub Actions for CI. They live in the terminal.

---

## Core design principles

1. **Zero friction instrumentation** — instrument an agent in under 60 seconds, one import change
2. **Never affect the developer's agent** — if PlayAgent fails internally, it logs silently and the agent continues
3. **Local-first** — all data in SQLite at `~/.playagent/db.sqlite`, nothing leaves the machine
4. **Terminal-native** — Rich CLI, color-coded, designed for developers who live in terminals
5. **Honest upgrade path** — no artificial feature limits in the free tier, upgrade trigger is genuine scale

---

## Technology decisions

| Concern | Choice | Reason |
|---|---|---|
| Language | Python 3.11 | Target user is Python developer |
| Storage | SQLite via `sqlite3` stdlib | Zero dependencies, local-first |
| CLI framework | Typer + Rich | Best-in-class terminal UX |
| Async support | `asyncio` + `contextvars` | Agents are often async |
| Session tracking | `contextvars.ContextVar` | Thread/async safe |
| Classifier LLM | `gpt-4o-mini` default | Cost efficient, configurable |
| Package management | `pyproject.toml` only | Modern Python standard |
| Testing | `pytest` | Industry standard |

---

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | none | Required for OpenAI adapter and classifier |
| `ANTHROPIC_API_KEY` | none | Required for Anthropic adapter |
| `PLAYAGENT_DB_PATH` | `~/.playagent/db.sqlite` | SQLite database location |
| `PLAYAGENT_CLASSIFIER_MODEL` | `gpt-4o-mini` | LLM model for failure classification |

All loaded via `python-dotenv` from `.env` file in project root.

---

## The five features in detail

### Feature 1 — Instrumentation

`@record` decorator:
- Wraps any Python function (sync or async)
- On call: creates a new Session in SQLite, stores function name as agent name, stores all kwargs as metadata
- Sets `_current_session` ContextVar to the new session ID
- On return: marks session complete, saves return value unchanged
- On exception: marks session failed, saves exception, re-raises
- Never crashes the wrapped function due to internal PlayAgent errors

`trace()` context manager:
- Alternative to `@record` for class-based or multi-file agents
- `with trace(name="my_agent") as session_id:` pattern
- Same session lifecycle as `@record`
- Yields session ID for use inside the block

`get_current_session_id()`:
- Returns active session ID from ContextVar
- Returns `None` if no active session

`_current_session`:
- `contextvars.ContextVar` — thread and async safe
- Set by both `@record` and `trace()`
- Read by adapters to associate LLM calls with sessions

---

### Feature 2 — Adapters

**OpenAI adapter** (`playagent/adapters/openai.py`):
- `from playagent.adapters.openai import OpenAI` replaces `from openai import OpenAI`
- Subclasses real OpenAI client
- Intercepts `chat.completions.create()` and `chat.completions.acreate()`
- Captures before call: model, messages, tools, temperature, max_tokens
- Captures after call: response content, tool_calls (name + arguments), usage (prompt_tokens, completion_tokens), finish_reason, latency_ms
- Creates `TraceEvent` and saves to SQLite
- If no active session: creates standalone session automatically
- On LLM error: captures error in TraceEvent, re-raises original exception
- Returns original response object unchanged

**Anthropic adapter** (`playagent/adapters/anthropic.py`):
- `from playagent.adapters.anthropic import Anthropic` replaces `from anthropic import Anthropic`
- Same pattern as OpenAI adapter
- Handles Anthropic response format differences:
  - Content is list of blocks, not single string
  - Tool use appears as `tool_use` content blocks
  - Tokens: `input_tokens` and `output_tokens` (not prompt/completion)
- Maps all to unified `TraceEvent` model

---

### Feature 3 — Assertion DSL

Entry point: `assert_trace(trace_id)` returns an `AssertionChain` object.

Methods on `AssertionChain`:
- `.tool_called(tool_name)` — asserts tool was called at least once
- `.no_tool_called(tool_name)` — asserts tool was never called
- `.before(other_tool)` — asserts previous tool was called before this one
- `.with_param(param_name, matcher)` — asserts tool was called with matching param
- `.exactly(n)` — asserts tool was called exactly n times

String matchers (imported from `playagent.assertions`):
- `contains(substring)` — param value contains substring
- `starts_with(prefix)` — param value starts with prefix
- `matches(pattern)` — param value matches regex
- `equals(value)` — exact equality

All methods return `self` for chaining.
All failures raise `AssertionFailedError` with actionable message.
`AssertionFailedError` is NOT a subclass of `AssertionError` — it is its own exception.

Error message format:
```
Expected tool 'search' to be called before 'summarize',
but 'summarize' was called at turn 3 and 'search' was never called in this session.
```

---

### Feature 4 — Failure Classifier

Entry point: `classify_trace(trace_id)` returns `ClassificationResult`.

Six failure types:
- `hallucination` — agent asserted facts not present in any tool response
- `wrong_tool` — agent called inappropriate tool for the task
- `infinite_loop` — same tool called 3+ times with identical/near-identical params
- `context_loss` — agent lost track of original user goal
- `timeout` — agent exceeded max turn count without completing goal
- `goal_drift` — agent completed wrong task

Fast path: if session has zero events, return `ClassificationResult(status="passed")` immediately — no LLM call.

Normal path:
1. Format full trace as structured prompt (each turn labeled by role, tool calls with params and responses)
2. Send to configured LLM with system prompt defining all six failure types with examples
3. Parse JSON response: `{status, failure_type, confidence, explanation}`
4. If confidence < 0.7: run second validation pass with focused confirmation prompt
5. Save result to SQLite linked to session
6. Return `ClassificationResult`

`evaluate(trace_id, expected_goal)` runs both `classify_trace()` and `score_goal()` together.

---

### Feature 5 — CLI

Built with Typer + Rich.

Commands:
```
playagent trace view <trace_id>
playagent trace list
playagent trace list --last N
playagent report
playagent report --last N
playagent report --format json
playagent doctor
playagent --version
```

Color mapping (from design system):
- Signal Green `#34d399` — pass, success, prompt ($)
- Fail Red `#f87171` — error, failed assertion
- Warn Amber `#fbbf24` — warning, low confidence
- Tool Cyan `#67e8f9` — tool call names
- Off-White `#f1f5f9` — primary values
- Muted Gray `#6b7280` — metadata keys, labels

Flags:
- `--quiet` — suppress Rich formatting
- `--ci` — plain text + JSON summary as final line

Data at `~/.playagent/db.sqlite` (configurable via `PLAYAGENT_DB_PATH`).

---

## What Claude Code must never do

- Never add dependencies not listed in `dependencies.md`
- Never create a web server, API endpoint, or HTTP listener
- Never send data to any external service except OpenAI/Anthropic APIs
- Never modify the return value of a wrapped agent function
- Never swallow exceptions that belong to the developer's code
- Never use an ORM — raw `sqlite3` stdlib only
- Never use `print()` in library code — use `logging` module
- Never use `AssertionError` for DSL failures — use `AssertionFailedError`

---

## How to handle errors internally

PlayAgent library code follows this rule:
- Wrap all internal storage operations in try/except
- On internal failure: `logging.warning("PlayAgent internal error: ...")` then continue
- Never let a PlayAgent internal error propagate to the developer's agent code
- LLM API errors from adapters: capture in TraceEvent, then re-raise to developer

---

## File ownership

Each file has one job. Never put logic from one feature into another feature's file.

| File | Owns |
|---|---|
| `playagent/models.py` | All dataclass/model definitions |
| `playagent/storage.py` | All SQLite read/write operations |
| `playagent/core.py` | `@record`, `trace()`, `get_current_session_id()`, `_current_session` |
| `playagent/adapters/openai.py` | OpenAI interception only |
| `playagent/adapters/anthropic.py` | Anthropic interception only |
| `playagent/assertions.py` | `assert_trace()`, `AssertionChain`, all matchers, `AssertionFailedError` |
| `playagent/classifier.py` | `classify_trace()`, `score_goal()`, `evaluate()` |
| `playagent/cli.py` | All CLI commands, Rich formatting |
| `playagent/__init__.py` | Public API exports only |
