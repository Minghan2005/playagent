"""LLM-based failure classification and goal scoring utilities for PlayAgent traces."""

from __future__ import annotations

import json
import os
from typing import Any

from playagent.models import ClassificationResult, TraceEvent, generate_id, now_utc
from playagent.storage import get_session, get_trace_events, save_classification

_CLASSIFIER_SYSTEM_PROMPT = """You are a strict evaluator of agent execution traces.
Classify the run as passed or failed and, if failed, choose exactly one failure type.

Failure types:
- hallucination: agent asserted facts, cited sources, or gave specific details
  not present in any tool response or provided context.
- wrong_tool: agent called a tool that was inappropriate or counterproductive for the task.
- infinite_loop: agent called the same tool 3+ times with identical or near-identical
  parameters without progress.
- context_loss: agent lost track of the original user goal mid-conversation.
- timeout: agent exceeded maximum turn count without completing the user's goal.
- goal_drift: agent completed a task but not the one the user requested.

Concrete examples:
- hallucination example: tool output says "invoice not found", but assistant says
  "invoice was paid on April 2."
- wrong_tool example: user asks to summarize invoice 123, but agent calls get_weather().
- infinite_loop example: agent calls search(query="invoice 123") on turns 3, 4, and 5
  with no new evidence.
- context_loss example: user asks for invoice summary, but assistant responds with
  account settings details.
- timeout example: many planning turns occur and no final answer is produced before
  max-turn budget.
- goal_drift example: user asks for invoice total, assistant returns policy-change
  summary instead.

Return ONLY JSON with this exact schema:
{"status":"passed|failed","failure_type":null|"hallucination|wrong_tool|infinite_loop|
context_loss|timeout|goal_drift","confidence":0.0,"explanation":"..."}
"""

_GOAL_SYSTEM_PROMPT = """You are a strict evaluator of whether an agent completed an expected goal.
Return ONLY JSON with schema:
{"completed":true|false,"score":0.0,"partial":true|false,"explanation":"..."}
"""

_VALID_FAILURE_TYPES = {
    "hallucination",
    "wrong_tool",
    "infinite_loop",
    "context_loss",
    "timeout",
    "goal_drift",
}


def _format_trace(events: list[TraceEvent]) -> str:
    lines: list[str] = []
    for event in events:
        lines.append(f"Turn {event.turn} | provider={event.provider} model={event.model}")
        lines.append(f"Messages: {json.dumps(event.messages, ensure_ascii=False)}")
        lines.append(f"Assistant response: {event.response_content}")
        if event.tool_calls:
            lines.append("Tool calls:")
            for tc in event.tool_calls:
                lines.append(
                    f"- name={tc.name} args={json.dumps(tc.arguments, ensure_ascii=False)} "
                    f"result={tc.result!r}"
                )
        else:
            lines.append("Tool calls: []")
        lines.append("")
    return "\n".join(lines).strip()


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    return cleaned


def _call_openai_json(system_prompt: str, user_prompt: str, model: str) -> dict[str, Any]:
    try:
        import openai
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "Classifier requires the openai package. Install it with: pip install playagent[openai]"
        ) from exc

    # Scenario: user forgot to set OPENAI_API_KEY before calling classify_trace().
    if not os.getenv("OPENAI_API_KEY"):
        raise OSError(
            "OPENAI_API_KEY is not set. "
            "Add it to your .env file or set it as an environment variable."
        )

    client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0,
    )
    content = response.choices[0].message.content if response.choices else "{}"
    cleaned = _strip_code_fences(content or "{}")

    # Scenario: LLM returns a non-JSON response (e.g. a refusal or markdown prose).
    # Log a warning and return a safe low-confidence failed result rather than crashing.
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        import logging

        preview = cleaned[:200]
        logging.warning(
            "Classifier returned invalid JSON. Raw response: %s. "
            "Returning low-confidence failed result.",
            preview,
        )
        return {
            "status": "failed",
            "failure_type": "context_loss",
            "confidence": 0.0,
            "explanation": (
                f"Classifier returned invalid JSON. Raw response: {preview!r}. "
                "Returning low-confidence failed result."
            ),
        }

    if not isinstance(parsed, dict):
        raise ValueError("Classifier response was not a JSON object.")
    return parsed


def _normalize_classification_payload(payload: dict[str, Any]) -> dict[str, Any]:
    status = str(payload.get("status", "failed"))
    failure_type_raw = payload.get("failure_type")
    failure_type = str(failure_type_raw) if failure_type_raw is not None else None
    if status == "passed":
        failure_type = None
    elif failure_type not in _VALID_FAILURE_TYPES:
        failure_type = "context_loss"

    confidence = float(payload.get("confidence", 0.0) or 0.0)
    confidence = max(0.0, min(1.0, confidence))
    explanation = str(
        payload.get("explanation", "No explanation provided.") or "No explanation provided."
    )

    return {
        "status": status,
        "failure_type": failure_type,
        "confidence": confidence,
        "explanation": explanation,
    }


def classify_trace(trace_id: str) -> ClassificationResult:
    """Classify a trace into passed/failed and a failure taxonomy type."""
    session = get_session(trace_id)
    events = get_trace_events(trace_id)

    model_name = os.getenv("PLAYAGENT_CLASSIFIER_MODEL", "gpt-4o-mini")

    if len(events) == 0:
        result = ClassificationResult(
            id=generate_id("cls"),
            session_id=trace_id,
            status="passed",
            failure_type=None,
            confidence=1.0,
            explanation="No events to classify.",
            model_used=model_name,
            created_at=now_utc(),
        )
        save_classification(result)
        return result

    trace_text = _format_trace(events)
    user_prompt = (
        f"Session ID: {trace_id}\n"
        f"Agent: {session.agent_name if session is not None else 'unknown'}\n\n"
        "Classify this trace:\n\n"
        f"{trace_text}"
    )

    first_payload = _call_openai_json(_CLASSIFIER_SYSTEM_PROMPT, user_prompt, model_name)
    first = _normalize_classification_payload(first_payload)

    chosen = first
    if first["confidence"] < 0.7:
        confirmation_prompt = (
            "Re-evaluate the same trace. If your first classification was low-confidence, "
            "choose the most supported classification from evidence in the trace only.\n\n"
            f"Trace:\n{trace_text}"
        )
        second_payload = _call_openai_json(
            _CLASSIFIER_SYSTEM_PROMPT, confirmation_prompt, model_name
        )
        second = _normalize_classification_payload(second_payload)
        chosen = second if second["confidence"] >= first["confidence"] else first

    result = ClassificationResult(
        id=generate_id("cls"),
        session_id=trace_id,
        status=chosen["status"],
        failure_type=chosen["failure_type"],
        confidence=chosen["confidence"],
        explanation=chosen["explanation"],
        model_used=model_name,
        created_at=now_utc(),
    )
    save_classification(result)
    return result


def score_goal(trace_id: str, expected_goal: str) -> dict[str, Any]:
    """Score whether the agent achieved an expected goal based on its trace."""
    events = get_trace_events(trace_id)
    if len(events) == 0:
        return {
            "completed": False,
            "score": 0.0,
            "partial": False,
            "explanation": "No events in session.",
        }

    model_name = os.getenv("PLAYAGENT_CLASSIFIER_MODEL", "gpt-4o-mini")
    trace_text = _format_trace(events)
    payload = _call_openai_json(
        _GOAL_SYSTEM_PROMPT,
        (
            f"Expected goal: {expected_goal}\n\n"
            "Determine if the goal was achieved from the trace below:\n\n"
            f"{trace_text}"
        ),
        model_name,
    )

    completed = bool(payload.get("completed", False))
    partial = bool(payload.get("partial", False))
    score = float(payload.get("score", 0.0) or 0.0)
    score = max(0.0, min(1.0, score))
    explanation = str(
        payload.get("explanation", "No explanation provided.") or "No explanation provided."
    )

    return {
        "completed": completed,
        "score": score,
        "partial": partial,
        "explanation": explanation,
    }


def evaluate(trace_id: str, expected_goal: str) -> dict[str, Any]:
    """Run both failure classification and goal scoring for a trace."""
    return {
        "classification": classify_trace(trace_id),
        "goal_score": score_goal(trace_id, expected_goal),
    }
