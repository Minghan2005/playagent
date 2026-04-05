# PlayAgent — 30 Build Prompts v0.1.0
> Use these in order. Complete setup.md before starting. Paste context.md + schema.md at the start of every new Claude Code session.

---

## How to use this file

1. Open VS Code with the `playagent` folder
2. Open Claude Code panel
3. **Start every new session by pasting:**
   > "Read context.md, architecture.md, schema.md, and dependencies.md in full before writing any code."
4. Paste the prompt exactly as written
5. After Claude Code finishes, run the acceptance check from testing.md
6. Only move to the next prompt after the check passes

---

## SESSION 1 — Foundation (Prompts 1–4)
> Paste context.md + schema.md + dependencies.md at the start of this session.

---

### Prompt 1 — Data Models

```
Build playagent/models.py with all four data models exactly as specified in schema.md.

Requirements:
- Use Python dataclasses with slots=True
- Add from __future__ import annotations at the top
- Implement generate_id(prefix) function using secrets.token_hex(4)
- Implement now_utc() function returning ISO 8601 UTC string
- Include all fields with correct types exactly as listed in schema.md
- Add a __repr__ for each model that shows id and status/name for easy debugging
- No external dependencies — stdlib only

Do not create any other files. models.py only.
```

---

### Prompt 2 — Storage Layer

```
Build playagent/storage.py implementing all SQLite operations as specified in schema.md.

Requirements:
- Use sqlite3 from stdlib only — no ORM, no sqlalchemy
- Implement all functions listed in the "Storage Functions" section of schema.md
- Use pathlib.Path for all file paths
- Get DB path from PLAYAGENT_DB_PATH env var, fallback to ~/.playagent/db.sqlite
- Create ~/.playagent/ directory automatically if it doesn't exist
- Use parameterized queries only — never string interpolation in SQL
- Wrap all operations in try/except — on failure log warning with logging.warning() and return None or empty list
- Implement the JSON serialization rules for metadata, messages, and tool_calls exactly as specified in schema.md
- Each function opens and closes its own connection — no global connection state
- Implement all indexes from schema.md

Implement the report aggregation queries as a get_report_stats(limit=None, db_path=None) function that returns a dict with: total_sessions, passed, failed, failure_type_breakdown (dict), avg_duration_seconds.

Do not create any other files. storage.py only.
```

---

### Prompt 3 — Core Instrumentation

```
Build playagent/core.py implementing @record decorator and trace() context manager.

Requirements:
- _current_session: contextvars.ContextVar[str | None] = ContextVar("_current_session", default=None)
- get_current_session_id() returns current value of _current_session or None
- @record decorator:
  - Works on both sync and async functions (detect with asyncio.iscoroutinefunction)
  - Accepts optional name= parameter for custom agent naming
  - On call: generate session ID, create Session with status="running", save to storage, set _current_session
  - On return: update Session status="passed", save, clear _current_session, return original value unchanged
  - On exception: update Session status="failed", save error message, clear _current_session, re-raise original exception
  - Use functools.wraps to preserve function metadata
  - Wrap all internal PlayAgent operations in try/except — log warning on failure, never crash developer's function
- trace() context manager:
  - Accepts name: str parameter (required)
  - Creates Session, sets _current_session, yields session_id
  - On exit: marks Session passed, saves, clears _current_session
  - On exception: marks Session failed with error, clears _current_session, re-raises

Import from playagent.storage and playagent.models only.
Do not create any other files. core.py only.
```

---

### Prompt 4 — OpenAI Adapter

```
Build playagent/adapters/openai.py implementing the OpenAI drop-in adapter.

Requirements:
- Import openai inside the file wrapped in try/except ImportError:
  raise ImportError("OpenAI adapter requires openai package. Install with: pip install playagent[openai]")
- Class OpenAI subclasses the real openai.OpenAI
- Class AsyncOpenAI subclasses the real openai.AsyncOpenAI
- Override chat.completions.create() to intercept calls
- Before call: record start time using time.monotonic()
- After call: calculate latency_ms, extract from response:
  - response_content: choices[0].message.content (str, default "")
  - tool_calls: build list of ToolCall from choices[0].message.tool_calls if present
    - Each tool call: name from function.name, arguments from json.loads(function.arguments), call_id from id
  - prompt_tokens: usage.prompt_tokens
  - completion_tokens: usage.completion_tokens
  - finish_reason: choices[0].finish_reason
- Get session_id from get_current_session_id()
- If no session: create standalone session with agent_name="standalone"
- Get turn count from storage.get_turn_count(session_id) + 1
- Create TraceEvent, save to storage
- If LLM raises exception: create TraceEvent with error=str(e), finish_reason="error", re-raise
- Return original response object completely unchanged
- Also override acreate() for AsyncOpenAI with identical logic using async/await

Do not modify any other files.
```

---

## SESSION 2 — Adapters & Assertions (Prompts 5–8)
> Start session by pasting context.md + schema.md + dependencies.md again.

---

### Prompt 5 — Anthropic Adapter

```
Build playagent/adapters/anthropic.py implementing the Anthropic drop-in adapter.

Requirements:
- Same structure as the OpenAI adapter but for Anthropic
- Import anthropic inside the file wrapped in try/except ImportError with helpful message
- Class Anthropic subclasses real anthropic.Anthropic
- Class AsyncAnthropic subclasses real anthropic.AsyncAnthropic
- Override messages.create() to intercept calls
- After call, handle Anthropic response format differences:
  - response_content: find first content block with type="text", use block.text (default "")
  - tool_calls: find all content blocks with type="tool_use":
    - name: block.name
    - arguments: block.input (already a dict, not JSON string)
    - call_id: block.id
  - prompt_tokens: response.usage.input_tokens
  - completion_tokens: response.usage.output_tokens
  - finish_reason: response.stop_reason (map "end_turn" → "stop", "tool_use" → "tool_calls")
- provider field on TraceEvent must be "anthropic"
- Everything else identical to OpenAI adapter: session handling, error handling, async variant

Do not modify any other files.
```

---

### Prompt 6 — Assertion DSL

```
Build playagent/assertions.py implementing the full tool-call assertion DSL.

Requirements:

AssertionFailedError:
- Custom exception class, NOT a subclass of AssertionError
- Takes message string
- Always includes: what was expected, what was found, which session

String matchers — each returns a Matcher object with a .match(value) method:
- contains(substring: str) — checks if str(value) contains substring (case-sensitive)
- starts_with(prefix: str) — checks if str(value) starts with prefix
- matches(pattern: str) — checks if re.search(pattern, str(value)) matches
- equals(value: Any) — checks exact equality with ==

AssertionChain class:
- __init__(self, trace_id: str) — loads all TraceEvents from storage, extracts flat list of ToolCall objects in order (across all turns)
- tool_called(tool_name: str) → self:
  - Checks if tool_name appears in tool call sequence
  - Raises AssertionFailedError if not found
  - Stores tool_name as "last referenced tool" for .before() and .with_param() chaining
- no_tool_called(tool_name: str) → self:
  - Raises AssertionFailedError if tool_name IS found
- before(other_tool: str) → self:
  - Uses "last referenced tool" as the tool that should come BEFORE other_tool
  - Raises AssertionFailedError with turn numbers if order is wrong
- with_param(param_name: str, matcher) → self:
  - Uses "last referenced tool" call
  - Finds the matching tool call
  - Evaluates matcher against arguments[param_name]
  - Raises AssertionFailedError with actual value if matcher fails
- exactly(n: int) → self:
  - Checks that "last referenced tool" was called exactly n times
  - Raises AssertionFailedError with actual count if wrong

assert_trace(trace_id: str) → AssertionChain:
- Entry point function
- Creates and returns AssertionChain

Error messages must be specific and actionable. Examples:
- "Expected tool 'search' to be called, but no tool calls were made in session sess_a1b2c3d4."
- "Expected tool 'search' to be called before 'summarize', but 'search' was called at turn 2 and 'summarize' was called at turn 1."
- "Expected tool 'search' param 'query' to contain 'invoice', but got: 'weather report'."

Do not create any other files. assertions.py only.
```

---

### Prompt 7 — Failure Classifier

```
Build playagent/classifier.py implementing the failure taxonomy classifier.

Requirements:

classify_trace(trace_id: str) → ClassificationResult:
1. Load session and all TraceEvents from storage
2. Fast path: if len(events) == 0, return ClassificationResult(status="passed", confidence=1.0, explanation="No events to classify.", failure_type=None)
3. Format trace as structured prompt string — each turn labeled, each tool call shown with name, arguments, and result
4. Call LLM (use PLAYAGENT_CLASSIFIER_MODEL env var, default "gpt-4o-mini") with:
   - System prompt defining all 6 failure types with concrete examples
   - User prompt with formatted trace
   - Instruct model to respond ONLY with JSON: {"status": "...", "failure_type": "...", "confidence": 0.0, "explanation": "..."}
5. Parse JSON response — strip markdown code fences if present
6. If confidence < 0.7: run second validation pass with focused confirmation prompt, use higher-confidence result
7. Save ClassificationResult to storage
8. Return ClassificationResult

System prompt for classifier must define each failure type precisely:
- hallucination: agent asserted facts, cited sources, or gave specific details not present in any tool response or provided context
- wrong_tool: agent called a tool that was inappropriate or counterproductive for the task
- infinite_loop: agent called the same tool 3+ times with identical or near-identical parameters without progress
- context_loss: agent lost track of the original user goal mid-conversation
- timeout: agent exceeded maximum turn count without completing the user's goal
- goal_drift: agent completed a task but not the one the user requested

score_goal(trace_id: str, expected_goal: str) → dict:
- Returns dict with: completed (bool), score (float 0-1), partial (bool), explanation (str)
- Uses LLM to evaluate if the agent achieved expected_goal based on the trace
- Fast path: empty session → {"completed": False, "score": 0.0, "partial": False, "explanation": "No events in session."}

evaluate(trace_id: str, expected_goal: str) → dict:
- Runs both classify_trace() and score_goal()
- Returns combined result: {"classification": ClassificationResult, "goal_score": dict}

Use openai package for LLM calls. Import inside function wrapped in try/except ImportError.
Do not create any other files.
```

---

### Prompt 8 — CLI

```
Build playagent/cli.py implementing all CLI commands using Typer and Rich.

Requirements:

Commands:
1. playagent trace view <trace_id>
   - Load session + all TraceEvents from storage
   - Display exactly as shown in design.md CLI output example
   - Session metadata block: id, agent_name, started_at, duration, status
   - For each turn: model, latency, user message, assistant response, tool calls
   - Tool calls prefixed with ⬡ in Tool Cyan (#67e8f9)
   - Status colored: "passed" in Signal Green (#34d399), "failed" in Fail Red (#f87171)

2. playagent trace list [--last N]
   - Table with columns: session, agent, status, started, duration
   - Default: last 20 sessions
   - Status colored by value

3. playagent report [--last N] [--format json]
   - Aggregated stats: total sessions, passed/failed counts, failure type breakdown, avg duration
   - Default: all sessions
   - --format json outputs raw JSON, no Rich formatting

4. playagent --version
   - Prints "PlayAgent v0.1.0"

Global flags:
- --quiet: suppress Rich formatting, plain text only
- --ci: plain text + final line is JSON summary {"passed": N, "failed": N, "total": N}

Color constants at top of file using design.md values:
SIGNAL_GREEN = "#34d399"
FAIL_RED = "#f87171"
WARN_AMBER = "#fbbf24"
TOOL_CYAN = "#67e8f9"
OFF_WHITE = "#f1f5f9"
MUTED_GRAY = "#6b7280"

Use rich.console.Console, rich.table.Table, rich.panel.Panel for formatting.
Use typer.Typer() as the app instance.
Entry point: app() function.
Do not create any other files.
```

---

## SESSION 3 — Wiring & Testing (Prompts 9–14)
> Start session by pasting context.md again.

---

### Prompt 9 — Public API (`__init__.py`)

```
Build playagent/__init__.py exporting the complete public API.

Export exactly these names — nothing more, nothing less:

From playagent.core:
  record, trace, get_current_session_id

From playagent.assertions:
  assert_trace, contains, starts_with, matches, equals, AssertionFailedError

From playagent.classifier:
  classify_trace, score_goal, evaluate

From playagent.models:
  Session, TraceEvent, ToolCall, ClassificationResult

Set __version__ = "0.1.0"
Set __all__ to list all exported names explicitly.

Adapters are NOT exported from __init__.py — they are imported directly:
  from playagent.adapters.openai import OpenAI
  from playagent.adapters.anthropic import Anthropic

Do not create any other files.
```

---

### Prompt 10 — Package Configuration

```
Build pyproject.toml for the playagent package.

Requirements:
[build-system]
- requires = ["setuptools>=68.0"]
- build-backend = "setuptools.backends.legacy:build"

[project]
- name = "playagent"
- version = "0.1.0"
- description = "Agent testing SDK. Instrument, assert, classify."
- requires-python = ">=3.11"
- license = {text = "MIT"}
- authors = [{name = "emartai", email = ""}]
- readme = "README.md"
- keywords = ["ai", "agents", "testing", "llm", "openai", "anthropic"]
- classifiers for Python 3.11, MIT license, development status alpha

Dependencies (exactly as listed in dependencies.md):
- typer>=0.12.0
- rich>=13.0.0
- python-dotenv>=1.0.0

Optional dependencies:
- openai = ["openai>=1.0.0"]
- anthropic = ["anthropic>=0.25.0"]
- all = ["openai>=1.0.0", "anthropic>=0.25.0"]
- dev = ["pytest>=8.0.0", "pytest-asyncio>=0.23.0", "pytest-cov>=5.0.0", "ruff>=0.4.0"]

[project.scripts]
- playagent = "playagent.cli:app"

[tool.ruff]
- line-length = 100
- target-version = "py311"
- select = ["E", "F", "I", "UP"]

[tool.pytest.ini_options]
- asyncio_mode = "auto"
- markers = integration description

[tool.setuptools.packages.find]
- where = ["."]
- include = ["playagent*"]
```

---

### Prompt 11 — Test Suite: Core & Storage

```
Build tests/conftest.py and tests/test_core.py and tests/test_storage.py.

conftest.py requirements:
- playagent_storage fixture: sets PLAYAGENT_DB_PATH to tmp_path/test.sqlite, calls init_db, yields db_path
- playagent_trace fixture: depends on playagent_storage, returns trace context manager from playagent.core
- sample_session fixture: creates and saves a Session with status="passed" using playagent_storage
- sample_trace_event fixture: creates and saves a TraceEvent with 2 ToolCalls using sample_session

test_core.py — test every behavior specified in context.md for Feature 1:
- test_record_decorator_sync: @record works on sync function, returns value unchanged
- test_record_decorator_async: @record works on async function
- test_record_sets_session_id: get_current_session_id() returns valid ID inside @record
- test_record_clears_session_id: get_current_session_id() returns None after @record completes
- test_record_exception_reraises: exceptions from wrapped function are re-raised
- test_record_exception_marks_failed: session status is "failed" when exception occurs
- test_trace_context_manager: trace() creates session, yields ID, marks passed on exit
- test_trace_exception: trace() marks session failed and re-raises on exception
- test_record_custom_name: name= parameter sets agent_name correctly

test_storage.py — test every storage function:
- test_init_db_creates_file
- test_save_and_get_session
- test_save_and_get_trace_events
- test_list_sessions_returns_recent_first
- test_save_classification_and_retrieve
- test_storage_failure_does_not_raise (mock sqlite3 to throw, confirm no exception propagates)
- test_json_roundtrip_for_metadata
- test_json_roundtrip_for_tool_calls

Mock all LLM calls. No real API calls in this file.
```

---

### Prompt 12 — Test Suite: Adapters

```
Build tests/test_adapters.py testing both OpenAI and Anthropic adapters.

Requirements:
- All tests use playagent_storage fixture from conftest.py
- All LLM calls are mocked — no real API calls

OpenAI adapter tests:
- test_openai_adapter_captures_trace: mock successful completion, verify TraceEvent saved with correct fields
- test_openai_adapter_captures_tool_calls: mock response with tool_calls, verify ToolCall objects saved correctly
- test_openai_adapter_captures_error: mock LLM exception, verify error captured in TraceEvent, exception re-raised
- test_openai_adapter_standalone_session: call adapter outside @record, verify standalone session created
- test_openai_adapter_returns_original_response: verify return value is original mock object unchanged
- test_openai_async_adapter_captures_trace: same as first test but for AsyncOpenAI

Anthropic adapter tests (same coverage):
- test_anthropic_adapter_captures_trace
- test_anthropic_adapter_captures_tool_use_blocks
- test_anthropic_adapter_captures_error
- test_anthropic_adapter_maps_tokens_correctly (input_tokens→prompt_tokens, output_tokens→completion_tokens)
- test_anthropic_adapter_maps_stop_reason (end_turn→stop, tool_use→tool_calls)

Use unittest.mock.patch and MagicMock throughout.
```

---

### Prompt 13 — Test Suite: Assertions & Classifier

```
Build tests/test_assertions.py and tests/test_classifier.py.

test_assertions.py:
- test_tool_called_passes_when_present
- test_tool_called_raises_when_absent
- test_no_tool_called_passes_when_absent
- test_no_tool_called_raises_when_present
- test_before_passes_correct_order
- test_before_raises_wrong_order
- test_with_param_contains_passes
- test_with_param_contains_fails
- test_with_param_starts_with
- test_with_param_matches_regex
- test_with_param_equals
- test_exactly_correct_count
- test_exactly_wrong_count
- test_chain_combined_assertions
- test_assertion_error_message_contains_tool_name
- test_assertion_error_message_contains_session_id
- test_assertion_error_is_not_assertion_error (isinstance check — must NOT be AssertionError subclass)
- test_empty_session_raises_on_tool_called

test_classifier.py:
- test_fast_path_empty_session: zero events → ClassificationResult(status="passed") with no LLM call
- test_classifies_hallucination: mock LLM returns hallucination JSON, verify result
- test_classifies_infinite_loop: mock LLM returns infinite_loop JSON, verify result
- test_low_confidence_triggers_second_pass: mock first call returns 0.5 confidence, verify second call made
- test_result_saved_to_storage: verify ClassificationResult is persisted after classify_trace()
- test_score_goal_completed: mock LLM returns completed=True
- test_score_goal_not_completed: mock LLM returns completed=False
- test_evaluate_runs_both: verify both classify and score_goal are called

Mock all LLM calls using unittest.mock.patch.
```

---

### Prompt 14 — Test Suite: CLI

```
Build tests/test_cli.py testing all CLI commands.

Use typer.testing.CliRunner for all tests.

Requirements:
- test_version: `playagent --version` outputs "PlayAgent v0.1.0"
- test_trace_list_empty: `playagent trace list` with no sessions shows empty table without error
- test_trace_list_with_sessions: shows correct session data in table
- test_trace_view_valid: `playagent trace view sess_test1234` shows session details
- test_trace_view_invalid: `playagent trace view sess_notfound` shows error message, exits 1
- test_report_empty: `playagent report` with no sessions shows zeroed stats without error
- test_report_with_data: shows correct aggregated stats
- test_report_json_format: `playagent report --format json` outputs valid JSON
- test_trace_list_last_n: `playagent trace list --last 5` returns max 5 results
- test_quiet_flag: `playagent trace list --quiet` outputs plain text without Rich markup
- test_ci_flag: `playagent report --ci` final line is valid JSON

All tests use playagent_storage fixture.
```

---

## SESSION 4 — Documentation & Launch Assets (Prompts 15–22)
> Start session by pasting context.md and design.md.

---

### Prompt 15 — Logo SVGs

```
Build three SVG files following the exact spec in design.md:
- assets/logo-dark.svg (dark background version, use dark color tokens)
- assets/logo-light.svg (light background version, use light color tokens)
- assets/logo-mark.svg (mark only — astronaut character, no wordmark or tagline)

Build each SVG exactly following the mark construction spec in design.md — all 17 elements in order:
shadow, legs, boots, body, arms, gloves, chest screen, play button, chest detail lines,
recording badge, helmet, visor outer, visor inner, eyes (both), smile, antenna, helmet bolts.

For logo-dark.svg and logo-light.svg:
- Include wordmark "PlayAgent" below the mark (IBM Plex Sans 700, 28px)
- Include tagline "AGENT TESTING SDK" below wordmark (IBM Plex Mono, 9px, letter-spacing 3px)
- Total SVG height: 360px to accommodate mark + wordmark + tagline

For logo-mark.svg:
- Mark only, viewBox="0 0 140 280", no text

Color tokens per design.md — use dark values for logo-dark.svg, light values for logo-light.svg.

Never use gradients, shadows (except the subtle ellipse shadow), or filters.
Every element uses only: rect, circle, ellipse, polygon, line, path.
```

---

### Prompt 16 — README

```
Build README.md following the exact structure and tone guidelines in design.md.

Structure (in this exact order):
1. Logo — centered, theme-aware using GitHub <picture> tag per design.md spec, width=80
2. Tagline — "Test your AI agents. Catch failures before your users do." — one sentence, plain English
3. Badges — build status, PyPI version, MIT license only. flat-square style, #34d399 color.
4. Install block:
   pip install playagent[all]
5. 30-second example — show @record + OpenAI adapter import swap, minimal
6. Trace output snippet — copy the CLI output example from design.md Section 4
7. CLI commands — table with 5 commands and descriptions
8. Why PlayAgent — exactly 3 bullets comparing to alternatives (LangSmith addressed directly and honestly)
9. License — MIT

Tone rules from design.md:
- Write for a senior developer who is skeptical and time-poor
- No marketing language. No "powerful", "seamless", "robust", "comprehensive"
- Show, don't tell. Code examples over prose descriptions.
- Every section skimmable in under 5 seconds
- Active voice, present tense
```

---

### Prompt 17 — docs/quickstart.md

```
Build docs/quickstart.md — a 5-minute getting started guide.

Structure:
1. Install (2 lines)
2. Instrument your first agent — @record example
3. Swap your OpenAI import — one line change
4. Run your agent — what you'll see in the terminal
5. Write your first assertion — tool_called example
6. Run the failure classifier — classify_trace example
7. View traces in the CLI — playagent trace list
8. Next steps — links to assertions.md and failure-types.md

Tone: same as README — direct, no filler, code-first.
Show real terminal output at each step.
Assume Python 3.11, playagent[all] installed, API keys in .env.
```

---

### Prompt 18 — docs/assertions.md

```
Build docs/assertions.md — the complete assertion DSL reference.

Structure:
1. Overview — one paragraph explaining what tool-call assertions are and why they matter
2. Entry point — assert_trace(trace_id) with example
3. Methods — each method with signature, description, example, and failure message format:
   - tool_called()
   - no_tool_called()
   - before()
   - with_param()
   - exactly()
4. String matchers — each with signature, description, and example:
   - contains()
   - starts_with()
   - matches()
   - equals()
5. Chaining — example of combining multiple assertions in one chain
6. AssertionFailedError — what it is, what it contains, how to catch it
7. Common patterns — 5 real-world assertion patterns with examples

Tone: reference documentation. Concise, no marketing. Every example is copy-paste runnable.
```

---

### Prompt 19 — docs/failure-types.md

```
Build docs/failure-types.md — the six failure types explained.

Structure:
1. Overview — one paragraph explaining the failure taxonomy concept
2. For each of the six failure types (hallucination, wrong_tool, infinite_loop, context_loss, timeout, goal_drift):
   - Name and one-sentence definition
   - When it occurs — 2-3 sentences
   - Concrete example — a short trace snippet showing the failure
   - How to fix it — 2-3 actionable suggestions
3. How to run classification — classify_trace() example
4. Confidence scores — what they mean, what to do when confidence is low
5. Custom thresholds — how to configure PLAYAGENT_CLASSIFIER_MODEL

Tone: clear, technical, actionable. No vague advice.
```

---

### Prompt 20 — CHANGELOG, LICENSE, CONTRIBUTING

```
Build three files:

CHANGELOG.md:
- Standard Keep a Changelog format (https://keepachangelog.com)
- v0.1.0 entry dated today (2026-04-05)
- Added section listing all 5 features: instrumentation, adapters, assertion DSL, failure classifier, CLI
- No unreleased section

LICENSE:
- MIT License
- Copyright (c) 2026 emartai
- Full MIT license text

CONTRIBUTING.md:
- How to report bugs (GitHub Issues, what to include)
- How to request features (GitHub Issues with "enhancement" label)
- How to submit a PR (fork, branch naming, tests required, ruff must pass)
- Development setup (pip install -e ".[dev,all]", pytest, ruff check)
- Code style (ruff, 100 char line length, type hints required)
- Commit message format (conventional commits: feat:, fix:, docs:, test:, chore:)
- Response time expectation (issues: 48 hours, PRs: 72 hours)

Keep CONTRIBUTING.md under 200 lines — developers won't read a wall of text.
```

---

### Prompt 21 — GitHub Actions CI

```
Build .github/workflows/ci.yml implementing the CI pipeline.

Requirements:
- Trigger on: push to main, pull_request to main
- Job: test
  - runs-on: ubuntu-latest
  - strategy matrix: python-version [3.11, 3.12]
  - Steps:
    1. Checkout
    2. Set up Python (uses matrix version)
    3. Install dependencies: pip install -e ".[dev,all]"
    4. Run ruff check: ruff check .
    5. Run ruff format check: ruff format --check .
    6. Run tests: pytest tests/ -v -m "not integration" --cov=playagent --cov-report=xml
    7. Upload coverage to Codecov (optional, skip if token not set)
- Job: build
  - Depends on test job passing
  - runs-on: ubuntu-latest
  - Steps:
    1. Checkout
    2. Set up Python 3.11
    3. Install build: pip install build
    4. Build package: python -m build
    5. Check dist contents

Build .github/workflows/publish.yml for PyPI release:
- Trigger on: push of tag matching v*.*.* pattern
- Job: publish
  - Steps:
    1. Checkout
    2. Set up Python 3.11
    3. Install build: pip install build twine
    4. Build: python -m build
    5. Publish to PyPI using PYPI_API_TOKEN secret
```

---

### Prompt 22 — GitHub Actions Marketplace Action

```
Build action.yml implementing the publishable GitHub Actions marketplace action.

The action runs PlayAgent's assertion tests on a specified test file and fails the workflow if the failure rate exceeds a threshold.

Requirements:
action.yml:
- name: PlayAgent Agent Test Gate
- description: Run PlayAgent agent tests and block merge on failure
- branding: icon=activity, color=green
- Inputs:
  - suite (required): path to test suite file
  - fail_threshold (optional, default "0.15"): failure rate threshold (0.0 to 1.0)
  - python_version (optional, default "3.11")
- Outputs:
  - failure_rate: float
  - passed: count
  - failed: count
  - total: count
- Runs: composite
- Steps:
  1. Set up Python
  2. Install playagent: pip install playagent[all]
  3. Run playagent report --format json, capture output
  4. Evaluate failure_rate against fail_threshold
  5. Set outputs
  6. Exit 1 if threshold exceeded

Include usage example in action.yml comments:
  uses: emartai/playagent@v0.1.0
  with:
    suite: ./tests/agent_suite.yaml
    fail_threshold: 0.15
  env:
    OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
```

---

## SESSION 5 — Integration & Launch (Prompts 23–30)
> Start session by pasting context.md. This session finishes the product.

---

### Prompt 23 — End-to-End Integration Test

```
Build tests/test_integration.py with a complete end-to-end test that exercises all 5 features together.

Mark all tests with @pytest.mark.integration — these are skipped by default.

test_full_pipeline:
1. Use @record to wrap a simple agent function
2. Inside the agent, use the OpenAI adapter (real API call with gpt-4o-mini)
3. Ask the agent: "Search for the weather in Lagos and summarize it" — use a mock tool
4. Run assert_trace() — verify tool was called
5. Run classify_trace() — verify result has status and confidence
6. Run playagent trace view via CliRunner — verify output renders without error
7. Run playagent report via CliRunner — verify stats updated

test_anthropic_full_pipeline:
- Same but using Anthropic adapter and claude-haiku-4-5-20251001

test_assertion_failure_is_caught:
- Run an agent that does NOT call "search"
- Verify assert_trace().tool_called("search") raises AssertionFailedError
- Verify the error message mentions the session ID and tool name

Requires OPENAI_API_KEY and ANTHROPIC_API_KEY in environment.
```

---

### Prompt 24 — Smoke Test Script

```
Build a file called scripts/smoke_test.py — a standalone script that verifies the full installation works.

This is NOT a pytest test — it's a script a user runs manually after installing PlayAgent to confirm everything works.

The script:
1. Imports all public API symbols from playagent — if any import fails, prints clear error and exits 1
2. Creates a mock session manually and saves it to storage
3. Runs assert_trace() on the mock session with a known-pass assertion
4. Runs classify_trace() with mocked LLM (set env var to use a fake model that returns hardcoded JSON)
5. Runs each CLI command via subprocess and verifies exit code 0
6. Prints "✓ PlayAgent v0.1.0 smoke test passed" if all checks pass
7. Prints specific failure reason and exits 1 if any check fails

Usage:
  python scripts/smoke_test.py

No external dependencies beyond playagent itself.
```

---

### Prompt 25 — .env.example and Environment Validation

```
Create two files:

.env.example:
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
PLAYAGENT_DB_PATH=~/.playagent/db.sqlite
PLAYAGENT_CLASSIFIER_MODEL=gpt-4o-mini

Add a validate_environment() function to playagent/core.py that:
- Checks if OPENAI_API_KEY is set when openai adapter is used
- Checks if ANTHROPIC_API_KEY is set when anthropic adapter is used
- Checks if PLAYAGENT_DB_PATH directory is writable
- Returns a list of warning strings (empty list = all good)
- Never raises — only warns via logging.warning()

Add a playagent doctor CLI command to cli.py:
  playagent doctor
  - Runs validate_environment()
  - Prints status for each check: ✓ or ✗
  - Prints "All checks passed" or lists issues found
  - This helps users debug setup problems

Update __init__.py to export validate_environment.
```

---

### Prompt 26 — Error Messages Audit

```
Review and improve error messages across the entire codebase.

For each of these scenarios, find the code that handles it and ensure the error message is specific and actionable:

1. User calls assert_trace() with a session ID that doesn't exist
   → "Session 'sess_notfound' not found. Run 'playagent trace list' to see available sessions."

2. User calls classify_trace() but OPENAI_API_KEY is not set
   → "OPENAI_API_KEY is not set. Add it to your .env file or set it as an environment variable."

3. User imports OpenAI adapter without openai installed
   → "OpenAI adapter requires the openai package. Install it with: pip install playagent[openai]"

4. SQLite database file is corrupted or unreadable
   → "Could not open PlayAgent database at {path}. Check file permissions or delete it to reset."

5. User runs playagent trace view with no trace ID argument
   → Typer handles this automatically — verify the help text is clear

6. Classifier returns invalid JSON
   → "Classifier returned invalid JSON. Raw response: {first 200 chars}. Returning low-confidence failed result."

For each: find the exact location in the code, improve the message if needed, add a comment explaining the user scenario.
Do not change any logic — only improve error messages and add helpful context.
```

---

### Prompt 27 — Final Package Polish

```
Final polish pass before launch. Make these specific improvements:

1. playagent/__init__.py:
   - Add a welcome message that prints once on first import if ~/.playagent/ doesn't exist:
     "PlayAgent v0.1.0 — creating local database at ~/.playagent/db.sqlite"
   - Then creates the directory and initializes the DB

2. playagent/cli.py:
   - Add a help text to every command that is one clear sentence explaining what it does
   - Add --help examples to the main app help text showing 3 common workflows

3. README.md:
   - Add a "Quick Links" section after badges: Quickstart | Assertions | Failure Types | Contributing
   - These link to the docs/ files

4. pyproject.toml:
   - Add project.urls with Homepage, Documentation, Repository, Issues pointing to github.com/emartai/playagent
   - Verify all metadata is correct for PyPI submission

5. All Python files:
   - Verify every public function has a docstring (one line minimum)
   - Verify every file has a module-level docstring explaining what the file owns
   - Run ruff check . and fix any issues

Do not change any behavior. Polish only.
```

---

### Prompt 28 — Pre-Launch Checklist Verification

```
Verify the complete package is launch-ready by checking every item in this list.
For each item, confirm it passes or identify what needs to be fixed.

Package structure:
- [ ] playagent/ package imports without error
- [ ] All 5 features are implemented and tested
- [ ] Public API exports match architecture.md exactly
- [ ] No circular imports

Tests:
- [ ] pytest tests/ -m "not integration" passes with 0 failures
- [ ] Coverage is above 80% overall
- [ ] ruff check . passes with 0 errors
- [ ] ruff format --check . passes

CLI:
- [ ] playagent --version works
- [ ] playagent --help works
- [ ] playagent trace list works on empty DB
- [ ] playagent doctor passes

Package metadata:
- [ ] pyproject.toml version is 0.1.0
- [ ] README.md exists and renders correctly (check markdown)
- [ ] LICENSE exists
- [ ] CHANGELOG.md has v0.1.0 entry

Assets:
- [ ] assets/logo-dark.svg exists and is valid SVG
- [ ] assets/logo-light.svg exists and is valid SVG

GitHub:
- [ ] .github/workflows/ci.yml exists
- [ ] action.yml exists
- [ ] .gitignore includes .env, .venv, .playagent/

Docs:
- [ ] docs/quickstart.md exists
- [ ] docs/assertions.md exists
- [ ] docs/failure-types.md exists

For any failing item: fix it before moving to Prompt 29.
```

---

### Prompt 29 — Initial Git Commit and Push

```
Prepare and execute the initial launch commit.

Steps:
mak sure evething that should be ignored are ignored in a .gitignore
1. Run ruff format . to format all Python files
2. Run ruff check . — fix any remaining issues
3. Run pytest tests/ -m "not integration" — confirm all pass
4. Run python -m build — confirm package builds without error

Then create the commit:
  git add .
  git commit -m "feat: PlayAgent v0.1.0 — initial release

  - Agent instrumentation (@record decorator and trace() context manager)
  - OpenAI and Anthropic drop-in adapters
  - Tool-call assertion DSL (assert_trace, contains, starts_with, matches, equals)
  - Failure taxonomy classifier (6 failure types, LLM-as-judge)
  - CLI with Rich output (trace view, trace list, report, doctor)
  - pytest plugin and GitHub Actions gate
  - Complete test suite (80%+ coverage)
  - Full documentation (quickstart, assertions reference, failure types)"

  git tag v0.1.0
  git push origin main
  git push origin v0.1.0

After push, verify:
- GitHub Actions CI workflow triggers and passes
- Tag v0.1.0 appears in GitHub releases
```

---

### Prompt 30 — PyPI Publish

```
Publish PlayAgent v0.1.0 to PyPI.

Steps:
1. Confirm PYPI_API_TOKEN is set as GitHub secret (done in setup.md)
2. Build the distribution:
   python -m build
   ls dist/
   # Should show: playagent-0.1.0.tar.gz and playagent-0.1.0-py3-none-any.whl

3. Verify the package contents:
   python -m twine check dist/*
   # Should show: PASSED for both files

4. Upload to PyPI:
   python -m twine upload dist/* --username __token__ --password $PYPI_API_TOKEN

5. Verify the upload:
   pip install playagent==0.1.0
   python -c "import playagent; print(playagent.__version__)"
   # Should print: 0.1.0

6. Visit https://pypi.org/project/playagent/ and confirm:
   - Package page shows version 0.1.0
   - Description renders correctly
   - Install command shows correctly

  OR make sure the publish.yml is ready and give me the step by step to complete it

7. Create GitHub Release:
   - Go to github.com/emartai/playagent/releases
   - New release from tag v0.1.0
   - Title: "PlayAgent v0.1.0 — Initial Release"
   - Description: copy from CHANGELOG.md v0.1.0 section
   - Attach dist/playagent-0.1.0.tar.gz and dist/playagent-0.1.0-py3-none-any.whl

PlayAgent v0.1.0 is now live.


```

---

## Prompt reference index

| # | What it builds | File(s) created |
|---|---|---|
| 1 | Data models | playagent/models.py |
| 2 | Storage layer | playagent/storage.py |
| 3 | Core instrumentation | playagent/core.py |
| 4 | OpenAI adapter | playagent/adapters/openai.py |
| 5 | Anthropic adapter | playagent/adapters/anthropic.py |
| 6 | Assertion DSL | playagent/assertions.py |
| 7 | Failure classifier | playagent/classifier.py |
| 8 | CLI | playagent/cli.py |
| 9 | Public API | playagent/__init__.py |
| 10 | Package config | pyproject.toml |
| 11 | Core & storage tests | tests/conftest.py, test_core.py, test_storage.py |
| 12 | Adapter tests | tests/test_adapters.py |
| 13 | Assertion & classifier tests | tests/test_assertions.py, test_classifier.py |
| 14 | CLI tests | tests/test_cli.py |
| 15 | Logo SVGs | assets/logo-*.svg |
| 16 | README | README.md |
| 17 | Quickstart | docs/quickstart.md |
| 18 | Assertions reference | docs/assertions.md |
| 19 | Failure types | docs/failure-types.md |
| 20 | Changelog, License, Contributing | CHANGELOG.md, LICENSE, CONTRIBUTING.md |
| 21 | GitHub Actions CI | .github/workflows/ci.yml, publish.yml |
| 22 | Marketplace action | action.yml |
| 23 | E2E integration test | tests/test_integration.py |
| 24 | Smoke test script | scripts/smoke_test.py |
| 25 | Environment validation | .env.example + updates to core.py, cli.py |
| 26 | Error messages audit | Improvements across all files |
| 27 | Final polish | Minor improvements across all files |
| 28 | Pre-launch checklist | Verification only |
| 29 | Git commit & push | Pushes to github.com/emartai/playagent |
| 30 | PyPI publish | Published to pypi.org/project/playagent |
