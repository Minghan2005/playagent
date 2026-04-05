# PlayAgent Quickstart (5 minutes)

## 1) Install

```bash
pip install playagent[all]
```

```bash
export OPENAI_API_KEY="..."
```

## 2) Instrument your first agent

```python
from playagent import record
from playagent.adapters.openai import OpenAI

client = OpenAI()

@record
def run_agent(user_input: str):
    return client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": user_input}],
    )
```

Expected terminal output after a run:

```text
>>> run_agent("Find invoice 123 and summarize it")
ChatCompletion(id='chatcmpl_abc123', model='gpt-4o', ...)
```

## 3) Swap your OpenAI import

Before:

```python
from openai import OpenAI
```

After:

```python
from playagent.adapters.openai import OpenAI
```

Expected terminal output:

```text
Import swapped successfully. Existing `client.chat.completions.create(...)` calls stay the same.
```

## 4) Run your agent

```python
response = run_agent("Find invoice 123 and summarize it")
print(response.choices[0].message.content)
```

Expected terminal output:

```text
Invoice 123 total is $842.19 and status is Paid.
```

## 5) Write your first assertion

```python
from playagent import assert_trace

trace_id = "sess_a1b2c3d4"
assert_trace(trace_id).tool_called("search")
```

Expected terminal output:

```text
(no output when assertion passes)
```

## 6) Run the failure classifier

```python
from playagent import classify_trace

result = classify_trace(trace_id)
print(result.status, result.failure_type, result.confidence)
```

Expected terminal output:

```text
failed hallucination 0.92
```

## 7) View traces in the CLI

```bash
playagent trace list
```

Expected terminal output:

```text
Recent Traces
session | agent | status | started | duration
sess_a1b2c3d4 | run_agent | passed | 2026-04-05T09:14:32+00:00 | 3.24s
```

## 8) Next steps

- Assertion DSL reference: [assertions.md](assertions.md)
- Failure taxonomy reference: [failure-types.md](failure-types.md)
