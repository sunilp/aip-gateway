"""LLM-backed policy decisions via a local Ollama-served Gemma 4 model.

Runs after deterministic policy passes. For routes that opt in via
`requires_llm_check: true` in policy.yaml, the LLM evaluates whether a
tool call is consistent with the route's declared intent. Failure modes
(unreachable Ollama, malformed JSON, timeout) default to deny.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Literal

import httpx


Decision = Literal["allow", "deny"]


@dataclass
class LLMPolicyConfig:
    enabled: bool = False
    model: str = "gemma4:e2b"
    endpoint: str = "http://127.0.0.1:11434"
    timeout_seconds: float = 5.0
    fallback: Decision = "deny"


@dataclass
class LLMDecision:
    decision: Decision
    reason: str
    latency_ms: int
    model: str

    def to_dict(self) -> dict:
        return {
            "llm_decision": self.decision,
            "llm_reason": self.reason,
            "llm_latency_ms": self.latency_ms,
            "llm_model": self.model,
        }


def build_prompt(
    *,
    route_intent: str,
    tool_name: str,
    arguments: dict | None,
    scope: list[str],
) -> str:
    """Construct the prompt sent to the LLM. Pure function for testability."""
    args_json = json.dumps(arguments or {}, sort_keys=True)
    scope_str = ", ".join(scope) if scope else "(none)"
    return (
        "You are a policy verifier for an MCP gateway. Decide whether the "
        "tool call below is consistent with the declared route intent.\n\n"
        f"Route intent: {route_intent}\n"
        f"Tool: {tool_name}\n"
        f"Arguments: {args_json}\n"
        f"Caller scope: {scope_str}\n\n"
        "Respond with exactly this JSON, nothing else:\n"
        '{"decision": "allow" | "deny", "reason": "<one short sentence>"}'
    )


def parse_response(raw: str) -> tuple[Decision, str]:
    """Parse the model's response. Defensive: malformed = deny."""
    text = (raw or "").strip()
    # Tolerate code fences if the model wraps the JSON.
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].lstrip()
    # Trim to the first JSON object on the line, if surrounding prose appears.
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return "deny", "malformed_llm_response"
    decision = data.get("decision")
    reason = data.get("reason", "")
    if decision not in ("allow", "deny"):
        return "deny", "invalid_decision_value"
    if not isinstance(reason, str):
        reason = str(reason)
    return decision, reason[:200]


def evaluate(
    *,
    config: LLMPolicyConfig,
    route_intent: str,
    tool_name: str,
    arguments: dict | None,
    scope: list[str],
    client: httpx.Client | None = None,
) -> LLMDecision:
    """Call the LLM and return a structured decision.

    On any transport or parse error, returns the configured fallback.
    """
    prompt = build_prompt(
        route_intent=route_intent,
        tool_name=tool_name,
        arguments=arguments,
        scope=scope,
    )
    payload = {
        "model": config.model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.0},
    }
    url = config.endpoint.rstrip("/") + "/api/generate"
    start = time.perf_counter()
    owns_client = client is None
    if owns_client:
        client = httpx.Client(timeout=config.timeout_seconds)
    try:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        body = resp.json()
        raw = body.get("response", "")
        decision, reason = parse_response(raw)
    except httpx.HTTPError as exc:
        decision = config.fallback
        reason = f"llm_unreachable:{type(exc).__name__}"
    except (ValueError, KeyError) as exc:
        decision = config.fallback
        reason = f"llm_response_error:{type(exc).__name__}"
    finally:
        if owns_client:
            client.close()
    latency_ms = int((time.perf_counter() - start) * 1000)
    return LLMDecision(
        decision=decision,
        reason=reason,
        latency_ms=latency_ms,
        model=config.model,
    )
