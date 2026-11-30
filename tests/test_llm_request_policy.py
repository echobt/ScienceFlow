from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from scienceflow.foundation.config.llm.llm_http import (
    _RequestPolicyTransport,
    build_llm_async_client,
    request_policy_for_stage,
)
from scienceflow.foundation.config.schema.settings import StageConfig


class _Capture(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self.seen: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        self.seen.append(request)
        return httpx.Response(200, json={"ok": True})


def _registry(tmp_path, policy):
    path = tmp_path / "models.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "models": {
                    "opus": {
                        "model": "bedrock/opus",
                        "endpoints": [{"url": "http://gw.example/v1", "key": "k"}],
                        **({"request_policy": policy} if policy is not None else {}),
                    },
                    "plain": {
                        "model": "plain-model",
                        "endpoints": [{"url": "http://gw.example/v1", "key": "k"}],
                    },
                },
                "defaults": {"code_models": ["opus"], "feedback_models": ["opus"]},
            }
        ),
        encoding="utf-8",
    )
    return StageConfig(model_config_path=str(path), api_key="k")


def _post(transport, body):
    async def go():
        async with httpx.AsyncClient(transport=transport) as client:
            await client.post("http://gw.example/v1/chat/completions", json=body)

    asyncio.run(go())


def test_policy_drops_params_and_adds_headers_for_its_model_only(tmp_path):
    stage = _registry(tmp_path, {"drop_params": ["temperature"], "headers": {"X-GoModel-User-Path": "/agents/sf"}})
    inner = _Capture()
    transport = _RequestPolicyTransport(inner, request_policy_for_stage(stage))
    _post(transport, {"model": "bedrock/opus", "temperature": 0.0, "messages": []})
    _post(transport, {"model": "plain-model", "temperature": 0.0, "messages": []})
    sent_opus, sent_plain = (json.loads(r.content) for r in inner.seen)
    assert "temperature" not in sent_opus and sent_opus["model"] == "bedrock/opus"
    assert inner.seen[0].headers["x-gomodel-user-path"] == "/agents/sf"
    assert int(inner.seen[0].headers["content-length"]) == len(inner.seen[0].content)
    assert sent_plain["temperature"] == 0.0
    assert "x-gomodel-user-path" not in inner.seen[1].headers


def test_replace_values_maps_tool_choice_none_to_auto(tmp_path):
    stage = _registry(tmp_path, {"replace_values": {"tool_choice": {"none": "auto"}}})
    inner = _Capture()
    transport = _RequestPolicyTransport(inner, request_policy_for_stage(stage))
    _post(transport, {"model": "bedrock/opus", "tool_choice": "none", "tools": [{"type": "function"}], "messages": []})
    _post(transport, {"model": "bedrock/opus", "tool_choice": "required", "messages": []})
    _post(transport, {"model": "plain-model", "tool_choice": "none", "messages": []})
    first, second, third = (json.loads(r.content) for r in inner.seen)
    assert first["tool_choice"] == "auto" and first["tools"] == [{"type": "function"}]
    assert second["tool_choice"] == "required"
    assert third["tool_choice"] == "none"


def test_end_with_user_closes_an_assistant_prefill_only(tmp_path):
    stage = _registry(tmp_path, {"end_with_user": "Continue."})
    inner = _Capture()
    transport = _RequestPolicyTransport(inner, request_policy_for_stage(stage))
    prefill = [{"role": "user", "content": "task"}, {"role": "assistant", "content": "summary"}]
    calls = [{"role": "user", "content": "task"},
             {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function"}]}]
    _post(transport, {"model": "bedrock/opus", "messages": prefill})
    _post(transport, {"model": "bedrock/opus", "messages": calls})
    _post(transport, {"model": "plain-model", "messages": prefill})
    first, second, third = (json.loads(r.content)["messages"] for r in inner.seen)
    assert first[-1] == {"role": "user", "content": "Continue."} and len(first) == 3
    assert second == calls
    assert third == prefill


def test_flatten_tool_history_only_without_tools(tmp_path):
    stage = _registry(tmp_path, {"flatten_tool_history": True})
    inner = _Capture()
    transport = _RequestPolicyTransport(inner, request_policy_for_stage(stage))
    history = [
        {"role": "user", "content": "task"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "bash", "arguments": "{\"cmd\": \"ls\"}"}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "a.txt"},
        {"role": "user", "content": "summarise"},
    ]
    _post(transport, {"model": "bedrock/opus", "messages": history})
    _post(transport, {"model": "bedrock/opus", "messages": history, "tools": [{"type": "function"}]})
    flat, kept = (json.loads(r.content)["messages"] for r in inner.seen)
    assert [m["role"] for m in flat] == ["user", "assistant", "user", "user"]
    assert "tool_calls" not in flat[1] and "bash" in flat[1]["content"] and "ls" in flat[1]["content"]
    assert flat[2] == {"role": "user", "content": "[tool result c1] a.txt"}
    assert kept == history


def test_no_policy_keeps_the_stock_transport(tmp_path):
    stage = _registry(tmp_path, None)
    assert request_policy_for_stage(stage) == {}
    client = build_llm_async_client(stage, pooled=False)
    assert client is not None
    assert not isinstance(client._transport, _RequestPolicyTransport)
    asyncio.run(client.aclose())


def test_policy_wraps_the_client_transport(tmp_path):
    stage = _registry(tmp_path, {"drop_params": ["temperature"]})
    client = build_llm_async_client(stage, pooled=False)
    assert isinstance(client._transport, _RequestPolicyTransport)
    asyncio.run(client.aclose())


def test_malformed_policy_fails_loudly(tmp_path):
    stage = _registry(tmp_path, {"drop_params": "temperature"})
    with pytest.raises(ValueError, match="request_policy"):
        build_llm_async_client(stage, pooled=False)
