# Copyright (C) 2026. Huawei Technologies Co., Ltd. All rights reserved.
#
# This program is free software; you can redistribute it and/or modify it under
# the terms of the MIT license.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY
# WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
# PARTICULAR PURPOSE. See the MIT License for more details.
#
# The name of Huawei and the contributors may not be used to endorse or promote
# products derived from this software without specific prior written permission.

"""Custom httpx.AsyncClient for LLM calls.

Always builds a controlled client (not just for ``use_proxy: true``) so we own:

* **Transport-level retries** (``retries=1``) — recover from a single failed
  ``connect`` / ``recv`` (typical when an upstream gateway closed an idle
  keep-alive connection between teleport node transitions).
* **No keep-alive** (``max_keepalive_connections=0``) — LLM traffic is < 1 QPS;
  reusing idle connections across multi-second / multi-minute gaps repeatedly
  hits ``APIConnectionError`` cascades when gateways like ``az.gptplus5.com``
  silently drop idle TCP. New TCP + TLS per request is ~50 ms, negligible
  compared to multi-second streaming responses.
* **Explicit per-phase timeouts** — short ``connect`` so DNS / SYN black-holes
  fast-fail and ``PooledLLM`` can rotate keys promptly; ``read`` / ``pool``
  retain ``stage.http_timeout`` for long streaming bodies.

Optional corporate proxy is wired through the same client when
``stage.use_proxy: true`` (reads ``http_proxy`` / ``HTTP_PROXY`` and
``USER_NAME`` / ``USER_PWD`` from the environment).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

if TYPE_CHECKING:
    from scienceflow.foundation.config.schema.settings import StageConfig

logger = logging.getLogger("scienceflow")

_EMPTY_SENTINEL = "EMPTY"

# httpx transport retries=1: one transparent retry on connect / read failures
# at the socket layer. Targets the keep-alive death-connection case where the
# first reuse fails but a fresh connection works. Higher values increase tail
# latency on real outages.
_HTTPX_TRANSPORT_RETRIES = 1

# Disable keep-alive (max_keepalive_connections=0) and cap concurrent
# connections per stage. ``max_connections`` is a safety cap; PooledLLM
# typically issues 1 in-flight per stage.
_HTTPX_MAX_CONNECTIONS = 20

# Short connect / write so socket-level black holes surface quickly and
# PooledLLM can rotate keys; read/pool retain stage.http_timeout for streams.
_HTTPX_CONNECT_TIMEOUT_SEC = 10.0
_HTTPX_WRITE_TIMEOUT_SEC = 30.0


def is_empty_api_key_sentinel(key: str | None) -> bool:
    """True when *key* is the literal placeholder ``EMPTY`` (case-insensitive)."""
    if not key:
        return False
    return key.strip().upper() == _EMPTY_SENTINEL


def _resolve_proxy_settings(stage: StageConfig) -> httpx.Proxy | None:
    """Return a transport-only proxy from env when ``stage.use_proxy``.

    Returns ``None`` when not using a proxy. An explicitly requested proxy
    must be configured so calls cannot silently fall back to a direct route.
    """
    if not stage.use_proxy:
        return None

    proxy_url = (
        os.environ.get("https_proxy")
        or os.environ.get("HTTPS_PROXY")
        or os.environ.get("http_proxy")
        or os.environ.get("HTTP_PROXY")
        or ""
    ).strip()
    if not proxy_url:
        raise ValueError(
            "use_proxy=true requires HTTPS_PROXY or HTTP_PROXY in the environment"
        )

    user = (os.environ.get("USER_NAME") or "").strip()
    pwd = (os.environ.get("USER_PWD") or "").strip()
    try:
        return httpx.Proxy(proxy_url, auth=(user, pwd) if user and pwd else None)
    except (ValueError, httpx.InvalidURL) as exc:
        raise ValueError("Invalid proxy URL configuration") from exc


def request_policy_for_stage(stage: StageConfig) -> dict[str, dict[str, Any]]:
    """Per concrete model, the request policy declared in the private model registry.

    A registry alias may carry ``"request_policy": {"drop_params": [...], "replace_values": {...},
    "end_with_user": "...", "flatten_tool_history": true, "headers": {...}}``.
    ``drop_params`` removes JSON body keys the provider refuses (Bedrock Claude Opus 5.5 / Fable 5.2
    behind gomodel answer HTTP 400 "`temperature` is deprecated for this model" to any temperature);
    ``replace_values`` maps one value of a top-level key to another, e.g. ``{"tool_choice": {"none": "auto"}}``:
    Bedrock's Converse API has no tool_choice "none", gomodel then omits toolConfig and Bedrock refuses a
    history that holds toolUse blocks (HTTP 400 "The toolConfig field must be defined"). ScienceFlow's
    turns that ask for "none" already discard any tool call the model returns (the stage-commit guard,
    the ephemeral session's empty tool_call_transformer), so "auto" keeps their behaviour;
    ``end_with_user`` is a short user message appended when ``messages`` ends on an assistant message
    without tool calls (the LNR protected-EDA summary is projected as assistant turns): Opus 5.5 / Fable 5.2
    answer HTTP 400 "This model does not support assistant message prefill";
    ``flatten_tool_history`` (bool): when a request carries NO tools but its history holds tool calls or tool
    results (ScienceFlow's tool-less summary turns), they are rewritten as plain text (the call as an
    assistant line, the result as a user line): Bedrock refuses toolUse / toolResult blocks without a
    toolConfig (HTTP 400 "The toolConfig field must be defined"), and gomodel sends none when tools are absent;
    ``headers`` adds non-secret gateway headers (for example ``X-GoModel-User-Path`` so the gateway's
    audit can tell this tool's requests apart). Keys are never read from here. The policy is keyed by
    the concrete ``model`` string because one client may serve several aliases.
    """
    from scienceflow.foundation.config.llm.model_registry import default_model_config_path

    path = Path(stage.model_config_path).expanduser() if stage.model_config_path else default_model_config_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    policy: dict[str, dict[str, Any]] = {}
    for spec in (payload.get("models") or {}).values() if isinstance(payload, dict) else ():
        raw = spec.get("request_policy") if isinstance(spec, dict) else None
        model = str(spec.get("model") or "").strip() if isinstance(spec, dict) else ""
        if not model or not isinstance(raw, dict):
            continue
        drop = raw.get("drop_params") or []
        headers = raw.get("headers") or {}
        replace = raw.get("replace_values") or {}
        end_with_user = raw.get("end_with_user") or ""
        flatten = raw.get("flatten_tool_history", False)
        if (
            not isinstance(flatten, bool)
            or not isinstance(end_with_user, str)
            or not isinstance(drop, list)
            or not isinstance(headers, dict)
            or not isinstance(replace, dict)
            or not all(isinstance(v, dict) for v in replace.values())
        ):
            raise ValueError(
                f"request_policy of model {model!r} must hold a list drop_params, a mapping headers, "
                "a mapping of mappings replace_values, a string end_with_user and a bool flatten_tool_history"
            )
        policy[model] = {
            "drop_params": frozenset(str(item) for item in drop),
            "replace_values": {str(k): dict(v) for k, v in replace.items()},
            "end_with_user": end_with_user.strip(),
            "flatten_tool_history": flatten,
            "headers": {str(k): str(v) for k, v in headers.items()},
        }
    return policy


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return "" if content is None else str(content)


def _flatten_tool_history(messages: list[Any]) -> list[Any] | None:
    """Tool calls and tool results as plain text; None when the history holds neither."""
    if not any(isinstance(m, dict) and (m.get("tool_calls") or m.get("role") == "tool") for m in messages):
        return None
    out: list[Any] = []
    for m in messages:
        if not isinstance(m, dict):
            out.append(m)
        elif m.get("role") == "assistant" and m.get("tool_calls"):
            lines = [_text_of(m.get("content"))] if _text_of(m.get("content")).strip() else []
            for call in m["tool_calls"]:
                fn = call.get("function") or {} if isinstance(call, dict) else {}
                lines.append(f"[tool call {call.get('id', '')} {fn.get('name', '')}] {fn.get('arguments', '')}")
            out.append({"role": "assistant", "content": "\n".join(lines)})
        elif m.get("role") == "tool":
            out.append({"role": "user", "content": f"[tool result {m.get('tool_call_id', '')}] {_text_of(m.get('content'))}"})
        else:
            out.append(m)
    return out


class _RequestPolicyTransport(httpx.AsyncBaseTransport):
    """Apply :func:`request_policy_for_stage` to each JSON POST body by its ``model`` field."""

    def __init__(self, inner: httpx.AsyncBaseTransport, policy: dict[str, dict[str, Any]]) -> None:
        self._inner = inner
        self._policy = policy

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and "json" in request.headers.get("content-type", ""):
            body = await request.aread()
            try:
                data = json.loads(body)
            except ValueError:
                data = None
            rule = self._policy.get(str(data.get("model") or "")) if isinstance(data, dict) else None
            if rule is not None:
                dropped = [key for key in rule["drop_params"] if key in data]
                for key in dropped:
                    data.pop(key)
                replaced = []
                for key, mapping in rule["replace_values"].items():
                    value = data.get(key)
                    if isinstance(value, (str, int, float, bool)) and value in mapping:
                        data[key] = mapping[value]
                        replaced.append(key)
                messages = data.get("messages")
                if rule["flatten_tool_history"] and not data.get("tools") and isinstance(messages, list):
                    flat = _flatten_tool_history(messages)
                    if flat is not None:
                        data["messages"] = messages = flat
                        replaced.append("messages")
                if (
                    rule["end_with_user"]
                    and isinstance(messages, list)
                    and messages
                    and isinstance(messages[-1], dict)
                    and messages[-1].get("role") == "assistant"
                    and not messages[-1].get("tool_calls")
                ):
                    messages.append({"role": "user", "content": rule["end_with_user"]})
                    replaced.append("messages")
                headers = request.headers.copy()
                headers.update(rule["headers"])
                content = json.dumps(data).encode("utf-8") if dropped or replaced else body
                headers["content-length"] = str(len(content))
                request = httpx.Request(
                    request.method,
                    request.url,
                    headers=headers,
                    content=content,
                    extensions=request.extensions,
                )
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


def build_llm_async_client(stage: StageConfig, *, pooled: bool) -> httpx.AsyncClient | None:
    """Build the httpx.AsyncClient passed to ``AsyncOpenAI(http_client=...)``.

    Returns ``None`` only when the effective API key is the ``EMPTY`` sentinel
    (caller wants no client at all — e.g. local mock setups). Otherwise returns
    a fully configured client even when ``use_proxy=False`` so we own transport
    retries, no-keep-alive, and explicit timeouts.
    """
    if pooled:
        if any(is_empty_api_key_sentinel(k) for k in stage.api_keys):
            return None
    elif is_empty_api_key_sentinel(stage.api_key):
        return None

    proxy = _resolve_proxy_settings(stage)

    timeout = httpx.Timeout(
        connect=_HTTPX_CONNECT_TIMEOUT_SEC,
        read=float(stage.http_timeout),
        write=_HTTPX_WRITE_TIMEOUT_SEC,
        pool=float(stage.http_timeout),
    )

    limits = httpx.Limits(
        max_keepalive_connections=0,
        max_connections=_HTTPX_MAX_CONNECTIONS,
    )

    # read before the try below: a malformed policy must fail loudly, not fall back to the SDK client
    policy = request_policy_for_stage(stage)
    try:
        transport = httpx.AsyncHTTPTransport(
            retries=_HTTPX_TRANSPORT_RETRIES,
            verify=True,
            limits=limits,
            proxy=proxy,
        )
        client_kwargs: dict[str, Any] = {
            "transport": _RequestPolicyTransport(transport, policy) if policy else transport,
            "timeout": timeout,
        }
        return httpx.AsyncClient(**client_kwargs)
    except Exception as e:
        if stage.use_proxy:
            raise ValueError(f"Could not configure proxy transport: {type(e).__name__}") from e
        logger.warning("[LLM] failed to build AsyncClient: %s", e)
        return None


def build_optional_proxy_async_client(
    stage: StageConfig, *, pooled: bool
) -> httpx.AsyncClient | None:
    """Backwards-compatible alias for :func:`build_llm_async_client`.

    Earlier the function only returned a client under ``use_proxy=true``; the
    new implementation returns a controlled client unconditionally so we can
    enforce no-keep-alive + transport retries on every LLM call.
    """
    return build_llm_async_client(stage, pooled=pooled)


def llm_extra_client_kwargs(stage: StageConfig) -> dict[str, object]:
    """``headers`` and ``http_asyncclient`` for OpenAI-compatible SDK.

    Always injects ``http_asyncclient`` (unless API key is the EMPTY sentinel)
    so the SDK never falls back to its default httpx client — that default
    keeps connections alive across calls and is exactly what causes the
    ``APIConnectionError`` cascade on teleport-reuse first calls.
    """
    extra: dict[str, object] = {}
    if stage.headers:
        extra["headers"] = dict(stage.headers)
    client = build_llm_async_client(stage, pooled=bool(stage.api_keys))
    if client is not None:
        extra["http_asyncclient"] = client
    return extra


async def aclose_llm_clients(llm: object) -> None:
    """Close OpenAI SDK client and shared custom httpx client(s) before loop exit."""
    from scienceflow.foundation.config.llm.llm_pool import PooledLLM

    async def _close_one(client: object) -> None:
        if client is None:
            return
        is_closed = getattr(client, "is_closed", None)
        try:
            if callable(is_closed) and is_closed():
                return
        except Exception:
            pass
        try:
            await client.close()
        except Exception as e:
            logger.debug("LLM client close: %s", e)

    instances = llm._instances if isinstance(llm, PooledLLM) else [llm]
    seen_http: set[int] = set()
    for inst in instances:
        await _close_one(getattr(inst, "client", None))
        http_c = getattr(inst, "http_asyncclient", None)
        if http_c is not None and id(http_c) not in seen_http:
            seen_http.add(id(http_c))
            await _close_one(http_c)
