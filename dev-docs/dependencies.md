# PlayAgent — Dependencies v0.1.0
> Claude Code must only use packages listed here. Adding unlisted packages requires explicit approval.

---

## Runtime dependencies

These are installed when a user runs `pip install playagent`.

| Package | Version | Why |
|---|---|---|
| `typer` | `>=0.12.0` | CLI framework. Cleaner than argparse, better than click for this use case. |
| `rich` | `>=13.0.0` | Terminal formatting — colors, tables, panels. The entire CLI aesthetic depends on this. |
| `openai` | `>=1.0.0` | Required to subclass the real OpenAI client. Marked optional — only needed if user uses OpenAI adapter. |
| `anthropic` | `>=0.25.0` | Required to subclass the real Anthropic client. Marked optional — only needed if user uses Anthropic adapter. |
| `python-dotenv` | `>=1.0.0` | Load `.env` file into environment variables. |

**Total runtime deps: 5.** Keep it this way.

---

## Optional dependency groups

In `pyproject.toml`, declare optional extras so users only install what they need:

```toml
[project.optional-dependencies]
openai = ["openai>=1.0.0"]
anthropic = ["anthropic>=0.25.0"]
all = ["openai>=1.0.0", "anthropic>=0.25.0"]
```

Install examples:
```bash
pip install playagent              # core only, no adapters
pip install playagent[openai]      # with OpenAI adapter
pip install playagent[anthropic]   # with Anthropic adapter
pip install playagent[all]         # everything
```

---

## Development dependencies

These are only installed in the dev environment, never shipped to users.

```toml
[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-cov>=5.0.0",
    "ruff>=0.4.0",
]
```

Install dev deps:
```bash
pip install -e ".[dev,all]"
```

| Package | Why |
|---|---|
| `pytest` | Test runner. Industry standard. |
| `pytest-asyncio` | Async test support — needed for testing async @record and async adapters. |
| `pytest-cov` | Coverage reporting. |
| `ruff` | Linter + formatter. Fast, modern, replaces flake8 + black + isort. |

---

## What we explicitly do NOT use

| Package | Why not |
|---|---|
| `sqlalchemy` | ORM is overkill. We have 3 tables. Use raw `sqlite3` stdlib. |
| `pydantic` | Too heavy for simple dataclasses. Python stdlib `dataclasses` is sufficient. |
| `alembic` | No migrations needed for a local SQLite file in v0.1.0. |
| `httpx` | We use the official OpenAI/Anthropic SDKs — they handle HTTP. |
| `requests` | Same reason as httpx. |
| `celery` | No background tasks in v0.1.0. |
| `redis` | No caching layer in v0.1.0. |
| `fastapi` | No web server in v0.1.0. |
| `flask` | Same. |
| `langchain` | We support LangChain via adapter, but don't depend on it. |
| `numpy` | No numerical computing needed. |
| `pandas` | No dataframes needed. Plain Python lists and dicts only. |
| `click` | Typer is built on Click. Never import Click directly. |

---

## stdlib modules used (no install needed)

| Module | Used for |
|---|---|
| `sqlite3` | Database — all storage operations |
| `dataclasses` | Data models |
| `contextvars` | Session tracking across async/threads |
| `asyncio` | Async function detection and wrapping |
| `json` | Serializing metadata, messages, tool calls |
| `logging` | Internal error logging (never print()) |
| `pathlib` | File paths (Path objects, not strings) |
| `secrets` | ID generation |
| `datetime` | UTC timestamps |
| `time` | Latency measurement (time.monotonic()) |
| `functools` | @wraps for decorator implementation |
| `typing` | Type hints |
| `re` | Regex matching in assertion matchers |
| `unittest.mock` | Mocking in tests (stdlib, not pytest-mock) |

---

## Python version

**Minimum: Python 3.11**

Reason: `tomllib` in stdlib (used by pyproject.toml tooling), better `typing` support, performance improvements, `ExceptionGroup` for cleaner error handling.

In `pyproject.toml`:
```toml
[project]
requires-python = ">=3.11"
```

---

## Dependency installation for development

After completing setup.md Step 4 (venv activated):

```powershell
pip install -e ".[dev,all]"
```

This installs:
- PlayAgent itself in editable mode
- All dev dependencies
- Both adapter dependencies

Verify:
```powershell
pip list | findstr -i "typer rich openai anthropic dotenv pytest ruff"
```

---

## Linting and formatting

Use `ruff` for everything — it replaces flake8, black, and isort in one tool.

`pyproject.toml` config:
```toml
[tool.ruff]
line-length = 100
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "I", "UP"]
```

Run before each commit:
```powershell
ruff check .
ruff format .
```

---

## Notes for Claude Code

- Use `sqlite3` from stdlib. Never import sqlalchemy or any other DB library.
- Use `dataclasses.dataclass` with `slots=True`. Never use pydantic.
- Use `time.monotonic()` for latency measurement — not `datetime.now()`.
- Use `logging.warning()` for internal errors — never `print()`.
- Use `pathlib.Path` for all file paths — never raw strings.
- Import `openai` and `anthropic` inside the adapter files only, wrapped in try/except ImportError with a helpful message.
