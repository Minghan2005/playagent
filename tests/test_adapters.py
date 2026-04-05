"""Tests for OpenAI and Anthropic PlayAgent adapters with fully mocked SDKs."""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
import types
from types import SimpleNamespace

import pytest

from playagent.core import record
from playagent.storage import get_trace_events, list_sessions


class _FakeOpenAIBase:
    _create_impl = staticmethod(lambda *args, **kwargs: None)
    _acreate_impl = staticmethod(lambda *args, **kwargs: None)

    def __init__(self, *args, **kwargs):
        _ = args, kwargs
        completions = SimpleNamespace(
            create=lambda *a, **k: self.__class__._create_impl(*a, **k),
            acreate=lambda *a, **k: self.__class__._acreate_impl(*a, **k),
        )
        self.chat = SimpleNamespace(completions=completions)


class _FakeAnthropicBase:
    _create_impl = staticmethod(lambda *args, **kwargs: None)

    def __init__(self, *args, **kwargs):
        _ = args, kwargs
        self.messages = SimpleNamespace(create=lambda *a, **k: self.__class__._create_impl(*a, **k))


@pytest.fixture
def openai_adapter_module(monkeypatch):
    fake_openai = types.ModuleType("openai")
    fake_openai.OpenAI = type("FakeOpenAI", (_FakeOpenAIBase,), {})
    fake_openai.AsyncOpenAI = type("FakeAsyncOpenAI", (_FakeOpenAIBase,), {})

    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    module = importlib.import_module("playagent.adapters.openai")
    module = importlib.reload(module)
    return module


@pytest.fixture
def anthropic_adapter_module(monkeypatch):
    fake_anthropic = types.ModuleType("anthropic")
    fake_anthropic.Anthropic = type("FakeAnthropic", (_FakeAnthropicBase,), {})
    fake_anthropic.AsyncAnthropic = type("FakeAsyncAnthropic", (_FakeAnthropicBase,), {})

    monkeypatch.setitem(sys.modules, "anthropic", fake_anthropic)
    module = importlib.import_module("playagent.adapters.anthropic")
    module = importlib.reload(module)
    return module


def _openai_response(
    *,
    model="gpt-4o",
    content="hello",
    tool_calls=None,
    finish_reason="stop",
    prompt=10,
    completion=5,
):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    choice = SimpleNamespace(message=message, finish_reason=finish_reason)
    usage = SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion)
    return SimpleNamespace(choices=[choice], usage=usage, model=model)


def _openai_tool_call(name: str, args: dict, call_id: str = "call_1"):
    fn = SimpleNamespace(name=name, arguments=json.dumps(args))
    return SimpleNamespace(function=fn, id=call_id)


def _anthropic_response(
    *, model="claude-3", content_blocks=None, in_tokens=11, out_tokens=7, stop_reason="end_turn"
):
    usage = SimpleNamespace(input_tokens=in_tokens, output_tokens=out_tokens)
    return SimpleNamespace(
        model=model, content=content_blocks or [], usage=usage, stop_reason=stop_reason
    )


def test_openai_adapter_captures_trace(playagent_storage, openai_adapter_module):
    openai_adapter_module.openai.OpenAI._create_impl = staticmethod(
        lambda *a, **k: _openai_response(content="The weather is sunny.")
    )

    client = openai_adapter_module.OpenAI(api_key="fake")

    @record
    def agent(prompt: str):
        return client.chat.completions.create(
            model="gpt-4o", messages=[{"role": "user", "content": prompt}]
        )

    result = agent("weather?")

    sessions = list_sessions(db_path=playagent_storage)
    events = get_trace_events(sessions[0].id, db_path=playagent_storage)
    assert result.choices[0].message.content == "The weather is sunny."
    assert len(events) == 1
    assert events[0].model == "gpt-4o"
    assert events[0].provider == "openai"
    assert events[0].prompt_tokens == 10


def test_openai_adapter_captures_tool_calls(playagent_storage, openai_adapter_module):
    tool_calls = [_openai_tool_call("search", {"query": "invoice 123"}, call_id="tc_a")]
    openai_adapter_module.openai.OpenAI._create_impl = staticmethod(
        lambda *a, **k: _openai_response(
            content="", tool_calls=tool_calls, finish_reason="tool_calls"
        )
    )
    client = openai_adapter_module.OpenAI(api_key="fake")

    @record
    def agent():
        return client.chat.completions.create(
            model="gpt-4o", messages=[{"role": "user", "content": "go"}]
        )

    agent()
    session = list_sessions(limit=1, db_path=playagent_storage)[0]
    events = get_trace_events(session.id, db_path=playagent_storage)
    assert len(events[0].tool_calls) == 1
    assert events[0].tool_calls[0].name == "search"
    assert events[0].tool_calls[0].arguments == {"query": "invoice 123"}
    assert events[0].tool_calls[0].call_id == "tc_a"


def test_openai_adapter_captures_error(playagent_storage, openai_adapter_module):
    openai_adapter_module.openai.OpenAI._create_impl = staticmethod(
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("openai failure"))
    )
    client = openai_adapter_module.OpenAI(api_key="fake")

    @record
    def agent():
        return client.chat.completions.create(
            model="gpt-4o", messages=[{"role": "user", "content": "go"}]
        )

    with pytest.raises(RuntimeError, match="openai failure"):
        agent()

    session = list_sessions(limit=1, db_path=playagent_storage)[0]
    events = get_trace_events(session.id, db_path=playagent_storage)
    assert events[-1].finish_reason == "error"
    assert events[-1].error == "openai failure"


def test_openai_adapter_standalone_session(playagent_storage, openai_adapter_module):
    openai_adapter_module.openai.OpenAI._create_impl = staticmethod(
        lambda *a, **k: _openai_response()
    )
    client = openai_adapter_module.OpenAI(api_key="fake")

    client.chat.completions.create(model="gpt-4o", messages=[{"role": "user", "content": "ping"}])

    sessions = list_sessions(limit=1, db_path=playagent_storage)
    assert sessions[0].agent_name == "standalone"
    assert sessions[0].status == "passed"


def test_openai_adapter_returns_original_response(playagent_storage, openai_adapter_module):
    response = _openai_response(content="exact object")
    openai_adapter_module.openai.OpenAI._create_impl = staticmethod(lambda *a, **k: response)
    client = openai_adapter_module.OpenAI(api_key="fake")

    returned = client.chat.completions.create(
        model="gpt-4o", messages=[{"role": "user", "content": "ping"}]
    )
    assert returned is response


def test_openai_async_adapter_captures_trace(playagent_storage, openai_adapter_module):
    async def impl(*a, **k):
        return _openai_response(content="async ok")

    openai_adapter_module.openai.AsyncOpenAI._create_impl = staticmethod(impl)
    openai_adapter_module.openai.AsyncOpenAI._acreate_impl = staticmethod(impl)
    client = openai_adapter_module.AsyncOpenAI(api_key="fake")

    async def run_call():
        return await client.chat.completions.create(
            model="gpt-4o", messages=[{"role": "user", "content": "ping"}]
        )

    result = asyncio.run(run_call())
    assert result.choices[0].message.content == "async ok"
    session = list_sessions(limit=1, db_path=playagent_storage)[0]
    events = get_trace_events(session.id, db_path=playagent_storage)
    assert events[0].provider == "openai"


def test_anthropic_adapter_captures_trace(playagent_storage, anthropic_adapter_module):
    content_blocks = [SimpleNamespace(type="text", text="The weather is sunny.")]
    anthropic_adapter_module.anthropic.Anthropic._create_impl = staticmethod(
        lambda *a, **k: _anthropic_response(content_blocks=content_blocks)
    )
    client = anthropic_adapter_module.Anthropic(api_key="fake")

    @record
    def agent():
        return client.messages.create(
            model="claude-3", messages=[{"role": "user", "content": "weather"}]
        )

    agent()
    session = list_sessions(limit=1, db_path=playagent_storage)[0]
    events = get_trace_events(session.id, db_path=playagent_storage)
    assert events[0].provider == "anthropic"
    assert events[0].response_content == "The weather is sunny."


def test_anthropic_adapter_captures_tool_use_blocks(playagent_storage, anthropic_adapter_module):
    blocks = [
        SimpleNamespace(type="tool_use", name="search", input={"query": "invoice"}, id="tool_1"),
    ]
    anthropic_adapter_module.anthropic.Anthropic._create_impl = staticmethod(
        lambda *a, **k: _anthropic_response(content_blocks=blocks, stop_reason="tool_use")
    )
    client = anthropic_adapter_module.Anthropic(api_key="fake")

    @record
    def agent():
        return client.messages.create(
            model="claude-3", messages=[{"role": "user", "content": "go"}]
        )

    agent()
    session = list_sessions(limit=1, db_path=playagent_storage)[0]
    events = get_trace_events(session.id, db_path=playagent_storage)
    assert len(events[0].tool_calls) == 1
    assert events[0].tool_calls[0].name == "search"
    assert events[0].tool_calls[0].arguments == {"query": "invoice"}


def test_anthropic_adapter_captures_error(playagent_storage, anthropic_adapter_module):
    anthropic_adapter_module.anthropic.Anthropic._create_impl = staticmethod(
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("anthropic failure"))
    )
    client = anthropic_adapter_module.Anthropic(api_key="fake")

    @record
    def agent():
        return client.messages.create(
            model="claude-3", messages=[{"role": "user", "content": "go"}]
        )

    with pytest.raises(RuntimeError, match="anthropic failure"):
        agent()

    session = list_sessions(limit=1, db_path=playagent_storage)[0]
    events = get_trace_events(session.id, db_path=playagent_storage)
    assert events[-1].finish_reason == "error"
    assert events[-1].error == "anthropic failure"


def test_anthropic_adapter_maps_tokens_correctly(playagent_storage, anthropic_adapter_module):
    blocks = [SimpleNamespace(type="text", text="done")]
    anthropic_adapter_module.anthropic.Anthropic._create_impl = staticmethod(
        lambda *a, **k: _anthropic_response(content_blocks=blocks, in_tokens=21, out_tokens=13)
    )
    client = anthropic_adapter_module.Anthropic(api_key="fake")

    @record
    def agent():
        return client.messages.create(
            model="claude-3", messages=[{"role": "user", "content": "go"}]
        )

    agent()
    session = list_sessions(limit=1, db_path=playagent_storage)[0]
    event = get_trace_events(session.id, db_path=playagent_storage)[0]
    assert event.prompt_tokens == 21
    assert event.completion_tokens == 13


def test_anthropic_adapter_maps_stop_reason(playagent_storage, anthropic_adapter_module):
    blocks = [SimpleNamespace(type="tool_use", name="search", input={"q": "x"}, id="id_1")]

    anthropic_adapter_module.anthropic.Anthropic._create_impl = staticmethod(
        lambda *a, **k: _anthropic_response(content_blocks=blocks, stop_reason="end_turn")
    )
    client = anthropic_adapter_module.Anthropic(api_key="fake")

    @record
    def agent_end_turn():
        return client.messages.create(
            model="claude-3", messages=[{"role": "user", "content": "go"}]
        )

    agent_end_turn()
    session = list_sessions(limit=1, db_path=playagent_storage)[0]
    event = get_trace_events(session.id, db_path=playagent_storage)[0]
    assert event.finish_reason == "stop"

    anthropic_adapter_module.anthropic.Anthropic._create_impl = staticmethod(
        lambda *a, **k: _anthropic_response(content_blocks=blocks, stop_reason="tool_use")
    )

    @record
    def agent_tool_use():
        return client.messages.create(
            model="claude-3", messages=[{"role": "user", "content": "go"}]
        )

    agent_tool_use()
    session2 = list_sessions(limit=1, db_path=playagent_storage)[0]
    event2 = get_trace_events(session2.id, db_path=playagent_storage)[0]
    assert event2.finish_reason == "tool_calls"
