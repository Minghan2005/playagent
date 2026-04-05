# PlayAgent — Testing Guide v0.1.0
> Defines what "done" means for each feature. Run these checks after every prompt to confirm it worked before moving to the next one.

---

## How to run tests

```powershell
# All tests (no LLM calls)
pytest tests/ -v

# With coverage
pytest tests/ -v --cov=playagent --cov-report=term-missing

# Integration tests only (real LLM calls, costs money)
pytest tests/ -v -m integration

# Skip integration tests (default)
pytest tests/ -v -m "not integration"

# Single test file
pytest tests/test_core.py -v

# Single test
pytest tests/test_core.py::test_record_decorator_sync -v
```

---

## Acceptance criteria by prompt

### Prompt 1 — models.py

**Pass when:**
```python
from playagent.models import Session, TraceEvent, ToolCall, ClassificationResult

# All four import without error
s = Session(id="sess_test1234", agent_name="test", status="running",
            started_at="2026-04-05T09:00:00+00:00", ended_at=None,
            metadata={}, error=None, classification=None)
assert s.id == "sess_test1234"
assert s.status == "running"
```

---

### Prompt 2 — storage.py

**Pass when:**
```python
from playagent.storage import init_db, save_session, get_session, list_sessions
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    db = Path(tmp) / "test.sqlite"
    init_db(db)
    assert db.exists()

    s = Session(id="sess_test1234", agent_name="test_agent", status="passed",
                started_at="2026-04-05T09:00:00+00:00", ended_at="2026-04-05T09:00:03+00:00",
                metadata={"user": "test"}, error=None, classification=None)
    save_session(s)

    loaded = get_session("sess_test1234", db_path=db)
    assert loaded.agent_name == "test_agent"
    assert loaded.metadata == {"user": "test"}

    sessions = list_sessions(db_path=db)
    assert len(sessions) == 1
```

---

### Prompt 3 — core.py

**Pass when:**
```powershell
# In Python REPL with venv active
python
```
```python
import os, tempfile
from pathlib import Path
tmp = tempfile.mkdtemp()
os.environ["PLAYAGENT_DB_PATH"] = str(Path(tmp) / "test.sqlite")

from playagent.core import record, get_current_session_id

@record
def my_agent(text):
    sid = get_current_session_id()
    assert sid is not None
    assert sid.startswith("sess_")
    return f"processed: {text}"

result = my_agent("hello")
assert result == "processed: hello"
print("✓ @record works")

# Test that exceptions are re-raised
@record
def broken_agent():
    raise ValueError("intentional error")

try:
    broken_agent()
    assert False, "should have raised"
except ValueError as e:
    assert str(e) == "intentional error"
    print("✓ exceptions re-raised correctly")

# Test session ID is None outside trace
from playagent.core import get_current_session_id
assert get_current_session_id() is None
print("✓ session ID is None outside trace")
```

---

### Prompt 4 — OpenAI adapter

**Pass when (mocked):**
```python
from unittest.mock import MagicMock, patch
import os, tempfile
from pathlib import Path
tmp = tempfile.mkdtemp()
os.environ["PLAYAGENT_DB_PATH"] = str(Path(tmp) / "test.sqlite")

from playagent.adapters.openai import OpenAI
from playagent.core import record
from playagent.storage import list_sessions, get_trace_events

# Mock the real OpenAI response
mock_response = MagicMock()
mock_response.choices[0].message.content = "The weather is sunny."
mock_response.choices[0].message.tool_calls = None
mock_response.choices[0].finish_reason = "stop"
mock_response.usage.prompt_tokens = 10
mock_response.usage.completion_tokens = 5
mock_response.model = "gpt-4o"

with patch("openai.resources.chat.completions.Completions.create", return_value=mock_response):
    client = OpenAI(api_key="fake-key")

    @record
    def my_agent(prompt):
        return client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}]
        )

    result = my_agent("What's the weather?")

sessions = list_sessions()
assert len(sessions) == 1
events = get_trace_events(sessions[0].id)
assert len(events) == 1
assert events[0].model == "gpt-4o"
assert events[0].provider == "openai"
assert events[0].prompt_tokens == 10
print("✓ OpenAI adapter captures trace correctly")
```

---

### Prompt 5 — Anthropic adapter

**Pass when (mocked):**
Same pattern as OpenAI but with Anthropic response format:
```python
# Mock response uses content blocks
mock_response.content = [MagicMock(type="text", text="The weather is sunny.")]
mock_response.usage.input_tokens = 10
mock_response.usage.output_tokens = 5
mock_response.stop_reason = "end_turn"
```

---

### Prompt 6 — Assertion DSL

**Pass when:**
```python
import os, tempfile, json
from pathlib import Path
tmp = tempfile.mkdtemp()
os.environ["PLAYAGENT_DB_PATH"] = str(Path(tmp) / "test.sqlite")

from playagent.models import Session, TraceEvent, ToolCall
from playagent.storage import save_session, save_trace_event, init_db
from playagent.assertions import assert_trace, contains, equals, AssertionFailedError

# Set up a fake session with tool calls
init_db(Path(tmp) / "test.sqlite")
s = Session(id="sess_test1234", agent_name="test", status="passed",
            started_at="2026-04-05T09:00:00+00:00", ended_at="2026-04-05T09:00:03+00:00",
            metadata={}, error=None, classification=None)
save_session(s)

event = TraceEvent(
    id="evt_test1234", session_id="sess_test1234", turn=1,
    model="gpt-4o", provider="openai",
    messages=[], response_content="done",
    tool_calls=[
        ToolCall(name="search", arguments={"query": "invoice #123"}, result="found", call_id=None),
        ToolCall(name="summarize", arguments={"text": "..."}, result="summary", call_id=None),
    ],
    prompt_tokens=10, completion_tokens=5, finish_reason="stop",
    latency_ms=500, error=None, created_at="2026-04-05T09:00:01+00:00"
)
save_trace_event(event)

# These should pass silently
assert_trace("sess_test1234").tool_called("search")
assert_trace("sess_test1234").tool_called("search").before("summarize")
assert_trace("sess_test1234").tool_called("search").with_param("query", contains("invoice"))
assert_trace("sess_test1234").no_tool_called("delete")
print("✓ Passing assertions work")

# This should raise AssertionFailedError
try:
    assert_trace("sess_test1234").tool_called("delete")
    assert False, "Should have raised"
except AssertionFailedError as e:
    assert "delete" in str(e)
    print(f"✓ AssertionFailedError raised: {e}")

# Ordering failure
try:
    assert_trace("sess_test1234").tool_called("summarize").before("search")
    assert False, "Should have raised"
except AssertionFailedError as e:
    print(f"✓ Order assertion failed correctly: {e}")
```

---

### Prompt 7 — Failure Classifier

**Pass when (mocked LLM):**
```python
from unittest.mock import patch, MagicMock

mock_response = MagicMock()
mock_response.choices[0].message.content = json.dumps({
    "status": "failed",
    "failure_type": "hallucination",
    "confidence": 0.92,
    "explanation": "The agent cited a source not present in any tool response."
})

with patch("openai.resources.chat.completions.Completions.create", return_value=mock_response):
    from playagent.classifier import classify_trace
    result = classify_trace("sess_test1234")
    assert result.status == "failed"
    assert result.failure_type == "hallucination"
    assert result.confidence == 0.92
    print(f"✓ Classifier works: {result.failure_type} ({result.confidence})")

# Fast path test (session with no events)
empty_session = Session(id="sess_empty001", ...)
save_session(empty_session)
result = classify_trace("sess_empty001")
assert result.status == "passed"
print("✓ Fast path works for empty session")
```

---

### Prompt 8 — CLI

**Pass when:**
```powershell
# These commands run without errors
playagent --version
playagent trace list
playagent report
playagent doctor

# With a real session in the DB
playagent trace view sess_test1234
playagent report --format json
```

Expected output format for `playagent trace list`:
```
  session      agent        status    started              duration
  sess_a1b2…   my_agent     passed    2026-04-05 09:14     3.24s
```

Expected output for `playagent --version`:
```
PlayAgent v0.1.0
```

---

### Prompt 9 — pytest plugin (conftest.py)

**Pass when:**
```python
# tests/test_example.py
def test_agent_with_fixture(playagent_trace, playagent_storage):
    # This test runs without error and uses isolated storage
    assert playagent_storage is not None
```

```powershell
pytest tests/test_example.py -v
# Should show: PASSED
```

---

### Prompt 10 — Integration test (end-to-end)

**Pass when (requires real API keys):**
```powershell
pytest tests/ -v -m integration
```

A real agent run is traced, assertions pass, classifier returns a result.

---

## Test file structure

### `tests/conftest.py`
```python
import os
import pytest
from pathlib import Path

@pytest.fixture
def playagent_storage(tmp_path):
    db_path = tmp_path / "test.sqlite"
    os.environ["PLAYAGENT_DB_PATH"] = str(db_path)
    from playagent.storage import init_db
    init_db(db_path)
    yield db_path
    # cleanup handled by tmp_path fixture

@pytest.fixture
def playagent_trace(playagent_storage):
    from playagent.core import trace
    return trace
```

### Marks
```python
# In pytest.ini or pyproject.toml
[tool.pytest.ini_options]
markers = [
    "integration: marks tests as requiring real LLM API calls (deselect with '-m not integration')",
]
asyncio_mode = "auto"
```

---

## Coverage targets

| Module | Target |
|---|---|
| `models.py` | 100% |
| `storage.py` | 90%+ |
| `core.py` | 85%+ |
| `adapters/openai.py` | 80%+ |
| `adapters/anthropic.py` | 80%+ |
| `assertions.py` | 90%+ |
| `classifier.py` | 75%+ |
| `cli.py` | 70%+ |
| **Overall** | **80%+** |

---

## What to do when a test fails

1. Read the full error message — PlayAgent errors are designed to be actionable
2. Check that `PLAYAGENT_DB_PATH` is set to a temp path in the test
3. Check that the mock matches the actual response structure
4. Check `~/.playagent/db.sqlite` isn't corrupted from a previous run
5. Run `pytest -v -s` to see print output during the failing test
6. If the issue is in storage, check `schema.md` for the exact table/column names
