# PlayAgent — Data Schema v0.1.0
> Single source of truth for all data models and SQLite schema. Every prompt references this file. Never deviate from these definitions.

---

## Python Data Models (`playagent/models.py`)

All models are Python `dataclasses` with `slots=True` for memory efficiency.
Use `from __future__ import annotations` at the top of the file.

---

### Session

Represents one complete agent run.

```python
@dataclass(slots=True)
class Session:
    id: str                          # "sess_" + 8 hex chars, e.g. "sess_a1b2c3d4"
    agent_name: str                  # function name or name= param from @record / trace()
    status: str                      # "running" | "passed" | "failed"
    started_at: str                  # ISO 8601 UTC, e.g. "2026-04-05T09:14:32.000Z"
    ended_at: str | None             # ISO 8601 UTC, None if still running
    metadata: dict                   # arbitrary kwargs from @record, serialized as JSON
    error: str | None                # exception message if status="failed", else None
    classification: str | None       # FK to ClassificationResult.id, None until classified
```

---

### TraceEvent

Represents one LLM API call within a session.

```python
@dataclass(slots=True)
class TraceEvent:
    id: str                          # "evt_" + 8 hex chars, e.g. "evt_b2c3d4e5"
    session_id: str                  # FK to Session.id
    turn: int                        # 1-indexed turn number within the session
    model: str                       # e.g. "gpt-4o", "claude-3-5-sonnet-20241022"
    provider: str                    # "openai" | "anthropic"
    messages: list[dict]             # full message history sent to LLM, serialized as JSON
    response_content: str            # assistant's text response (extracted from response)
    tool_calls: list[ToolCall]       # all tool calls in this turn, may be empty list
    prompt_tokens: int               # input tokens used
    completion_tokens: int           # output tokens used
    finish_reason: str               # "stop" | "tool_calls" | "length" | "error"
    latency_ms: int                  # total API call duration in milliseconds
    error: str | None                # API error message if call failed, else None
    created_at: str                  # ISO 8601 UTC timestamp
```

---

### ToolCall

Represents one tool call within a TraceEvent. Not stored in its own table — serialized as JSON within TraceEvent.

```python
@dataclass(slots=True)
class ToolCall:
    name: str                        # tool function name, e.g. "search", "get_weather"
    arguments: dict                  # parsed JSON arguments, e.g. {"query": "invoice #123"}
    result: str | None               # tool response content, None if not captured
    call_id: str | None              # provider's tool call ID (for correlation), None if not available
```

---

### ClassificationResult

Represents the output of the failure classifier for a session.

```python
@dataclass(slots=True)
class ClassificationResult:
    id: str                          # "cls_" + 8 hex chars, e.g. "cls_c3d4e5f6"
    session_id: str                  # FK to Session.id
    status: str                      # "passed" | "failed"
    failure_type: str | None         # None if passed, else one of the six types below
    confidence: float                # 0.0 to 1.0
    explanation: str                 # plain English explanation of result
    model_used: str                  # which LLM was used for classification
    created_at: str                  # ISO 8601 UTC timestamp
```

**Valid `failure_type` values:**
- `"hallucination"`
- `"wrong_tool"`
- `"infinite_loop"`
- `"context_loss"`
- `"timeout"`
- `"goal_drift"`
- `None` (when status is "passed")

---

## SQLite Schema

Database file: `~/.playagent/db.sqlite` (or `PLAYAGENT_DB_PATH`)

All tables use TEXT for IDs and timestamps. JSON fields stored as TEXT.
All tables include `created_at` for ordering.

---

### sessions table

```sql
CREATE TABLE IF NOT EXISTS sessions (
    id              TEXT PRIMARY KEY,
    agent_name      TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'running',
    started_at      TEXT NOT NULL,
    ended_at        TEXT,
    metadata        TEXT NOT NULL DEFAULT '{}',   -- JSON
    error           TEXT,
    classification  TEXT,                          -- FK to classifications.id
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status);
CREATE INDEX IF NOT EXISTS idx_sessions_created_at ON sessions(created_at);
```

---

### trace_events table

```sql
CREATE TABLE IF NOT EXISTS trace_events (
    id                  TEXT PRIMARY KEY,
    session_id          TEXT NOT NULL,
    turn                INTEGER NOT NULL,
    model               TEXT NOT NULL,
    provider            TEXT NOT NULL,
    messages            TEXT NOT NULL DEFAULT '[]',    -- JSON
    response_content    TEXT NOT NULL DEFAULT '',
    tool_calls          TEXT NOT NULL DEFAULT '[]',    -- JSON array of ToolCall dicts
    prompt_tokens       INTEGER NOT NULL DEFAULT 0,
    completion_tokens   INTEGER NOT NULL DEFAULT 0,
    finish_reason       TEXT NOT NULL DEFAULT 'stop',
    latency_ms          INTEGER NOT NULL DEFAULT 0,
    error               TEXT,
    created_at          TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_trace_events_session_id ON trace_events(session_id);
CREATE INDEX IF NOT EXISTS idx_trace_events_turn ON trace_events(session_id, turn);
```

---

### classifications table

```sql
CREATE TABLE IF NOT EXISTS classifications (
    id              TEXT PRIMARY KEY,
    session_id      TEXT NOT NULL,
    status          TEXT NOT NULL,
    failure_type    TEXT,
    confidence      REAL NOT NULL DEFAULT 0.0,
    explanation     TEXT NOT NULL DEFAULT '',
    model_used      TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_classifications_session_id ON classifications(session_id);
```

---

## ID Generation

All IDs are generated the same way — prefix + `secrets.token_hex(4)`:

```python
import secrets

def generate_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(4)}"

# Usage:
session_id = generate_id("sess")       # → "sess_a1b2c3d4"
event_id = generate_id("evt")          # → "evt_b2c3d4e5"
classification_id = generate_id("cls") # → "cls_c3d4e5f6"
```

---

## Timestamp Format

All timestamps are UTC ISO 8601 strings:

```python
from datetime import datetime, timezone

def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()
# → "2026-04-05T09:14:32.123456+00:00"
```

---

## JSON Serialization Rules

For fields stored as JSON TEXT in SQLite:

- `metadata` (Session) → `json.dumps(dict)`, loaded with `json.loads()`
- `messages` (TraceEvent) → `json.dumps(list)`, loaded with `json.loads()`
- `tool_calls` (TraceEvent) → `json.dumps([tc.__dict__ for tc in tool_calls])`, loaded and reconstructed as `ToolCall` dataclasses

ToolCall serialization:
```python
# Save
tool_calls_json = json.dumps([
    {"name": tc.name, "arguments": tc.arguments, "result": tc.result, "call_id": tc.call_id}
    for tc in tool_calls
])

# Load
tool_calls = [
    ToolCall(name=tc["name"], arguments=tc["arguments"], result=tc.get("result"), call_id=tc.get("call_id"))
    for tc in json.loads(tool_calls_json)
]
```

---

## Storage Functions (`playagent/storage.py`)

The complete list of functions `storage.py` must implement:

```python
def get_db_path() -> Path
def init_db(db_path: Path) -> None              # creates tables if not exist
def get_connection(db_path: Path | None = None) # returns sqlite3.Connection

def save_session(session: Session) -> None
def update_session(session: Session) -> None
def get_session(session_id: str) -> Session | None
def list_sessions(limit: int = 50) -> list[Session]

def save_trace_event(event: TraceEvent) -> None
def get_trace_events(session_id: str) -> list[TraceEvent]  # ordered by turn ASC
def get_turn_count(session_id: str) -> int

def save_classification(result: ClassificationResult) -> None
def get_classification(session_id: str) -> ClassificationResult | None
```

All functions:
- Open and close their own connection (no global connection state)
- Wrap in try/except — on failure log warning and return None/empty list
- Use parameterized queries only — never string interpolation in SQL

---

## Report Aggregation Queries

Used by `playagent report` CLI command:

```sql
-- Total sessions
SELECT COUNT(*) FROM sessions;

-- Pass/fail breakdown
SELECT status, COUNT(*) as count FROM sessions GROUP BY status;

-- Failure type breakdown
SELECT failure_type, COUNT(*) as count
FROM classifications
WHERE failure_type IS NOT NULL
GROUP BY failure_type
ORDER BY count DESC;

-- Average session duration (in seconds)
SELECT AVG(
    (julianday(ended_at) - julianday(started_at)) * 86400
) FROM sessions WHERE ended_at IS NOT NULL;

-- Recent sessions (last N)
SELECT * FROM sessions ORDER BY created_at DESC LIMIT ?;
```
