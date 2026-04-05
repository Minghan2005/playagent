# PlayAgent — Architecture v0.1.0

---

## Complete folder structure

```
playagent/                          ← repo root
│
├── playagent/                      ← Python package
│   ├── __init__.py                 ← public API exports
│   ├── models.py                   ← all data models (Session, TraceEvent, ToolCall, ClassificationResult)
│   ├── storage.py                  ← all SQLite operations
│   ├── core.py                     ← @record, trace(), get_current_session_id(), _current_session
│   ├── assertions.py               ← assert_trace(), AssertionChain, matchers, AssertionFailedError
│   ├── classifier.py               ← classify_trace(), score_goal(), evaluate()
│   ├── cli.py                      ← all CLI commands (Typer + Rich)
│   │
│   ├── adapters/
│       ├── __init__.py
│       ├── openai.py               ← OpenAI drop-in adapter
│       └── anthropic.py            ← Anthropic drop-in adapter
│
│   └── personas/
│       └── __init__.py
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py                 ← pytest fixtures, tmp SQLite path
│   ├── test_core.py                ← @record and trace() tests
│   ├── test_storage.py             ← storage layer tests
│   ├── test_assertions.py          ← DSL tests
│   ├── test_classifier.py          ← classifier tests (mocked LLM)
│   ├── test_adapters.py            ← adapter tests (mocked OpenAI/Anthropic)
│   └── test_cli.py                 ← CLI command tests
│
├── assets/
│   ├── logo-dark.svg               ← dark background logo
│   ├── logo-light.svg              ← light background logo
│   └── logo-mark.svg               ← mark only, no wordmark
│
├── docs/
│   ├── quickstart.md               ← 5-minute getting started guide
│   ├── assertions.md               ← full DSL reference
│   └── failure-types.md            ← 6 failure types with examples
│
├── .github/
│   └── workflows/
│       ├── ci.yml                  ← GitHub Actions CI pipeline
│       └── publish.yml             ← PyPI publish workflow
│
├── action.yml                      ← GitHub Actions marketplace action
├── pyproject.toml                  ← package metadata, dependencies, CLI entry point
├── README.md                       ← per design system spec
├── CHANGELOG.md                    ← v0.1.0 release notes
├── LICENSE                         ← MIT
├── CONTRIBUTING.md                 ← contribution guidelines
├── .env                            ← local secrets (gitignored)
├── .env.example                    ← committed template
└── .gitignore
```

---

## Module dependency graph

```
cli.py
  └── core.py
  └── storage.py
  └── assertions.py
  └── classifier.py
  └── models.py

core.py
  └── storage.py
  └── models.py

adapters/openai.py
  └── core.py          (reads _current_session via get_current_session_id())
  └── storage.py
  └── models.py

adapters/anthropic.py
  └── core.py
  └── storage.py
  └── models.py

assertions.py
  └── storage.py
  └── models.py

classifier.py
  └── storage.py
  └── models.py

storage.py
  └── models.py        (only dependency)

models.py
  └── (no internal dependencies — pure dataclasses)
```

**Rule:** `models.py` and `storage.py` are the foundation. Nothing imports `cli.py`. Nothing imports `adapters/` from within the library. Circular imports are impossible by this structure.

---

## Data flow — normal agent run

```
Developer's agent function
        │
        ▼
   @record decorator (core.py)
        │  creates Session, sets _current_session ContextVar
        ▼
   Agent logic runs
        │
        ▼
   OpenAI/Anthropic API call
        │  intercepted by adapter
        ▼
   Adapter (adapters/openai.py or adapters/anthropic.py)
        │  reads _current_session from ContextVar
        │  captures request + response
        │  creates TraceEvent
        │  saves to SQLite
        ▼
   Original API response returned to agent
        │
        ▼
   Agent logic continues
        │
        ▼
   @record decorator
        │  marks Session complete
        │  saves to SQLite
        ▼
   Original return value returned to developer
```

---

## Data flow — assertion

```
Developer calls assert_trace(trace_id)
        │
        ▼
   AssertionChain created (assertions.py)
        │
        ▼
   .tool_called("search") called
        │  loads TraceEvents from SQLite
        │  extracts tool call sequence
        │  evaluates assertion
        │  stores pending assertion state
        ▼
   .before("summarize") called
        │  evaluates ordering against tool call sequence
        ▼
   .with_param("query", contains("invoice")) called
        │  evaluates param matcher against stored tool call arguments
        ▼
   Final assertion raises AssertionFailedError or passes silently
```

---

## Data flow — classification

```
Developer calls classify_trace(trace_id)
        │
        ▼
   classifier.py loads Session + all TraceEvents from SQLite
        │
        ▼
   Fast path check: zero events? → return ClassificationResult(status="passed")
        │
        ▼
   Format trace as structured prompt string
        │
        ▼
   LLM API call (gpt-4o-mini default)
        │
        ▼
   Parse JSON response → ClassificationResult
        │
        ▼
   Confidence check: < 0.7? → second validation pass
        │
        ▼
   Save ClassificationResult to SQLite
        │
        ▼
   Return ClassificationResult to developer
```

---

## SQLite database location

```
~/.playagent/db.sqlite
```

Resolved at runtime: `Path.home() / ".playagent" / "db.sqlite"`
Override with `PLAYAGENT_DB_PATH` environment variable.
Directory created automatically on first run if it doesn't exist.

---

## Public API surface (`__init__.py` exports)

```python
# Core instrumentation
from playagent import record          # @record decorator
from playagent import trace           # trace() context manager
from playagent import get_current_session_id

# Assertions
from playagent import assert_trace
from playagent.assertions import contains, starts_with, matches, equals
from playagent.assertions import AssertionFailedError

# Classification
from playagent import classify_trace
from playagent import score_goal
from playagent import evaluate

# Models (for type hints)
from playagent.models import Session, TraceEvent, ToolCall, ClassificationResult
```

Adapters are imported directly — not re-exported from `__init__.py`:
```python
from playagent.adapters.openai import OpenAI
from playagent.adapters.anthropic import Anthropic
```

---

## Session ID format

All session IDs use the format: `sess_` + 8 lowercase alphanumeric characters.
Example: `sess_a1b2c3d4`

Generated using `secrets.token_hex(4)` prefixed with `sess_`.

---

## Error handling architecture

```
Internal PlayAgent errors (storage failures, parse errors):
  → logging.warning("PlayAgent internal error: {e}")
  → continue silently
  → developer's code is never affected

LLM API errors (rate limit, invalid key, timeout):
  → capture in TraceEvent.error field
  → re-raise original exception to developer

Assertion failures:
  → raise AssertionFailedError with actionable message
  → never caught internally

CLI errors:
  → Typer handles and displays with Rich formatting
  → exit code 1 on error
```

---

## Async support

Both `@record` and `trace()` detect whether the wrapped function is async using `asyncio.iscoroutinefunction()`.

If async: use `async def` wrapper, `await` the original function.
If sync: use regular `def` wrapper, call the original function directly.

`contextvars.ContextVar` is natively safe for both async and threaded contexts — each async task and each thread gets its own context automatically.

Both adapter variants (sync and async OpenAI/Anthropic) use the same `get_current_session_id()` function — it works correctly in all contexts.

---

## Testing architecture

- All tests use a temporary SQLite database via `tmp_path` pytest fixture
- `conftest.py` sets `PLAYAGENT_DB_PATH` to the tmp path before each test
- No test makes real LLM API calls — all LLM calls are mocked with `unittest.mock.patch`
- `test_adapters.py` mocks the real OpenAI/Anthropic clients
- `test_classifier.py` mocks the LLM API call, tests the formatting and parsing logic
- Integration tests (real LLM calls) are marked `@pytest.mark.integration` and skipped by default
- Run integration tests with: `pytest -m integration`

---

## Build order (mirrors prompt.md)

1. `models.py` — foundation, no dependencies
2. `storage.py` — depends only on models
3. `core.py` — depends on storage + models
4. `adapters/openai.py` — depends on core + storage + models
5. `adapters/anthropic.py` — same
6. `assertions.py` — depends on storage + models
7. `classifier.py` — depends on storage + models
8. `cli.py` — depends on everything
9. `__init__.py` — wire up public API
10. Tests, docs, packaging, CI
