# PlayAgent Failure Types

## 1) Overview

PlayAgent classifies failed runs into six concrete failure types so you can debug behavior quickly, track regressions, and prioritize fixes by root cause instead of symptoms.

## 2) Failure taxonomy

### Hallucination
**Definition:** The agent states facts or sources that are not present in tool output or given context.

**When it occurs:**
The model composes a confident answer from priors instead of retrieved evidence. It often appears after weak retrieval, missing citation checks, or over-aggressive summarization.

**Concrete example:**

```text
turn 1: tool search(query="invoice 123") -> "No invoice found"
turn 2: assistant -> "Invoice 123 was paid on April 2."
```

**How to fix it:**
- Require evidence grounding before final answers.
- Add assertions for citation/tool-result consistency.
- Lower generation temperature for factual tasks.

### Wrong_tool
**Definition:** The agent calls a tool that does not match the task.

**When it occurs:**
Routing logic maps user intent to the wrong capability (for example weather lookup during billing workflows). This usually comes from weak intent classification or ambiguous prompts.

**Concrete example:**

```text
user: "Summarize invoice 123"
turn 1: tool get_weather(location="Lagos")
```

**How to fix it:**
- Add explicit tool selection rules in system prompts.
- Add tests asserting required/forbidden tools per scenario.
- Add intent classification before tool invocation.

### Infinite_loop
**Definition:** The agent repeats the same tool call 3+ times with no progress.

**When it occurs:**
The planner fails to detect that retries are not changing state. You see repeated calls with identical or near-identical parameters and no completion signal.

**Concrete example:**

```text
turn 3: tool search(query="invoice 123")
turn 4: tool search(query="invoice 123")
turn 5: tool search(query="invoice 123")
```

**How to fix it:**
- Add max retry limits per tool.
- Add loop-break conditions based on unchanged responses.
- Add fallback escalation path when retries fail.

### Context_loss
**Definition:** The agent loses the original user goal mid-run.

**When it occurs:**
Long interaction history or irrelevant tool outputs push the model away from initial intent. The response starts solving adjacent problems instead of the requested one.

**Concrete example:**

```text
user: "Find invoice 123 and summarize it"
turn 1: tool search(query="invoice 123")
turn 2: assistant -> "Here is a summary of your account settings"
```

**How to fix it:**
- Re-inject user goal every planning turn.
- Trim irrelevant context before model calls.
- Add assertions on goal keywords in final outputs.

### Timeout
**Definition:** The agent exceeds allowed turns without completing the task.

**When it occurs:**
The workflow lacks a clear completion criterion or wastes turns in low-value actions. Often appears with weak planning or no terminal condition.

**Concrete example:**

```text
turn 1..12: repeated planning + partial checks
final: no completed answer
```

**How to fix it:**
- Enforce max-turn budget with explicit termination.
- Add progress checks at each turn.
- Return partial result + clear failure reason when budget is exhausted.

### Goal_drift
**Definition:** The agent completes a task, but not the requested task.

**When it occurs:**
The agent converges on a related objective and stops early. The output can look coherent while still missing the user’s target deliverable.

**Concrete example:**

```text
user: "Extract invoice total"
assistant: "Here is a summary of invoice policy changes"
```

**How to fix it:**
- Add explicit success criteria tied to user request.
- Validate final output against expected-goal checks.
- Add `score_goal` tests in CI for critical workflows.

## 3) How to run classification

```python
from playagent import classify_trace

result = classify_trace("sess_a1b2c3d4")
print(result.status, result.failure_type, result.confidence)
```

## 4) Confidence scores

- `0.90–1.00`: strong signal, usually safe to auto-triage.
- `0.70–0.89`: usable signal, review high-impact failures.
- `< 0.70`: weak signal, inspect trace manually.

When confidence is low, run targeted assertions (`assert_trace`) and inspect `playagent trace view <trace_id>` before deciding on root cause.

## 5) Custom thresholds and model selection

Set classifier model with environment variable:

```bash
export PLAYAGENT_CLASSIFIER_MODEL=gpt-4o-mini
```

If you need stricter behavior, keep the model constant and adjust your CI policy threshold (for example, fail only when `confidence >= 0.80`).
