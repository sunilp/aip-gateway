"""Tests for the LLM-backed policy module.

Ollama is mocked via a fake httpx.Client; no network calls.
"""
from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from aip_gateway.llm_policy import (
    LLMPolicyConfig,
    build_prompt,
    evaluate,
    parse_response,
)


class _FakeResponse:
    def __init__(self, status_code: int, body: dict[str, Any]) -> None:
        self.status_code = status_code
        self._body = body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "fake error",
                request=httpx.Request("POST", "http://test"),
                response=httpx.Response(self.status_code),
            )

    def json(self) -> dict[str, Any]:
        return self._body


class _FakeClient:
    def __init__(self, response: _FakeResponse | Exception) -> None:
        self._response = response
        self.last_payload: dict[str, Any] | None = None
        self.last_url: str | None = None

    def post(self, url: str, json: dict[str, Any]) -> _FakeResponse:  # noqa: A002
        self.last_url = url
        self.last_payload = json
        if isinstance(self._response, Exception):
            raise self._response
        return self._response

    def close(self) -> None:
        pass


class TestBuildPrompt:
    def test_includes_required_fields(self):
        prompt = build_prompt(
            route_intent="transfer between own accounts only",
            tool_name="transfer_funds",
            arguments={"to": "acct-123", "amount": 100},
            scope=["tool:transfer_funds"],
        )
        assert "transfer between own accounts only" in prompt
        assert "transfer_funds" in prompt
        assert "acct-123" in prompt
        assert "tool:transfer_funds" in prompt

    def test_handles_empty_arguments(self):
        prompt = build_prompt(
            route_intent="x",
            tool_name="t",
            arguments=None,
            scope=[],
        )
        assert "{}" in prompt
        assert "(none)" in prompt

    def test_arguments_are_deterministic_order(self):
        a = build_prompt(route_intent="x", tool_name="t", arguments={"b": 1, "a": 2}, scope=[])
        b = build_prompt(route_intent="x", tool_name="t", arguments={"a": 2, "b": 1}, scope=[])
        assert a == b


class TestParseResponse:
    def test_clean_allow(self):
        decision, reason = parse_response('{"decision": "allow", "reason": "matches intent"}')
        assert decision == "allow"
        assert reason == "matches intent"

    def test_clean_deny(self):
        decision, reason = parse_response('{"decision": "deny", "reason": "out of scope"}')
        assert decision == "deny"
        assert reason == "out of scope"

    def test_unwraps_code_fence(self):
        decision, _ = parse_response('```json\n{"decision": "allow", "reason": "ok"}\n```')
        assert decision == "allow"

    def test_extracts_json_from_surrounding_prose(self):
        decision, _ = parse_response('Here is my answer: {"decision": "deny", "reason": "no"} thanks')
        assert decision == "deny"

    def test_malformed_returns_deny(self):
        decision, reason = parse_response("not json at all")
        assert decision == "deny"
        assert reason == "malformed_llm_response"

    def test_invalid_decision_value_returns_deny(self):
        decision, reason = parse_response('{"decision": "maybe", "reason": "..."}')
        assert decision == "deny"
        assert reason == "invalid_decision_value"

    def test_truncates_long_reason(self):
        long = "x" * 500
        _, reason = parse_response(json.dumps({"decision": "allow", "reason": long}))
        assert len(reason) <= 200

    def test_empty_input_returns_deny(self):
        decision, reason = parse_response("")
        assert decision == "deny"


class TestEvaluate:
    def _config(self, **overrides):
        defaults = dict(
            enabled=True,
            model="gemma4:e2b",
            endpoint="http://fake:11434",
            timeout_seconds=1.0,
            fallback="deny",
        )
        defaults.update(overrides)
        return LLMPolicyConfig(**defaults)

    def test_allow_path(self):
        fake = _FakeClient(_FakeResponse(200, {"response": '{"decision":"allow","reason":"ok"}'}))
        result = evaluate(
            config=self._config(),
            route_intent="transfer between own accounts only",
            tool_name="transfer_funds",
            arguments={"to": "own-acct"},
            scope=["tool:transfer_funds"],
            client=fake,
        )
        assert result.decision == "allow"
        assert result.reason == "ok"
        assert result.model == "gemma4:e2b"
        assert result.latency_ms >= 0
        assert fake.last_url == "http://fake:11434/api/generate"
        assert fake.last_payload["model"] == "gemma4:e2b"
        assert fake.last_payload["stream"] is False
        assert fake.last_payload["options"]["temperature"] == 0.0

    def test_deny_path(self):
        fake = _FakeClient(_FakeResponse(200, {"response": '{"decision":"deny","reason":"out of intent"}'}))
        result = evaluate(
            config=self._config(),
            route_intent="x",
            tool_name="t",
            arguments=None,
            scope=[],
            client=fake,
        )
        assert result.decision == "deny"
        assert result.reason == "out of intent"

    def test_unreachable_falls_back(self):
        fake = _FakeClient(httpx.ConnectError("connection refused"))
        result = evaluate(
            config=self._config(fallback="deny"),
            route_intent="x",
            tool_name="t",
            arguments=None,
            scope=[],
            client=fake,
        )
        assert result.decision == "deny"
        assert result.reason.startswith("llm_unreachable:")

    def test_unreachable_with_fallback_allow(self):
        fake = _FakeClient(httpx.ConnectError("connection refused"))
        result = evaluate(
            config=self._config(fallback="allow"),
            route_intent="x",
            tool_name="t",
            arguments=None,
            scope=[],
            client=fake,
        )
        assert result.decision == "allow"

    def test_5xx_falls_back(self):
        fake = _FakeClient(_FakeResponse(503, {}))
        result = evaluate(
            config=self._config(fallback="deny"),
            route_intent="x",
            tool_name="t",
            arguments=None,
            scope=[],
            client=fake,
        )
        assert result.decision == "deny"
        assert result.reason.startswith("llm_unreachable:")

    def test_malformed_response_denies(self):
        fake = _FakeClient(_FakeResponse(200, {"response": "this is not json"}))
        result = evaluate(
            config=self._config(),
            route_intent="x",
            tool_name="t",
            arguments=None,
            scope=[],
            client=fake,
        )
        assert result.decision == "deny"
        assert result.reason == "malformed_llm_response"

    def test_to_dict_round_trips(self):
        fake = _FakeClient(_FakeResponse(200, {"response": '{"decision":"allow","reason":"ok"}'}))
        result = evaluate(
            config=self._config(),
            route_intent="x",
            tool_name="t",
            arguments=None,
            scope=[],
            client=fake,
        )
        d = result.to_dict()
        assert d["llm_decision"] == "allow"
        assert d["llm_reason"] == "ok"
        assert d["llm_model"] == "gemma4:e2b"
        assert "llm_latency_ms" in d
