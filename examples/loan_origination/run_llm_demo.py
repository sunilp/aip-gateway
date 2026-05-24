#!/usr/bin/env python3
"""AIP Gateway demo: Gemma 4 E2B as the LLM policy layer.

Deterministic policy decides "can this agent call this tool at all."
The LLM policy decides "is this call consistent with the route's
declared intent." Same gateway, same audit log, two layers of defense.

This demo focuses on `tool:disburse_funds`. The deterministic policy
lets a disbursement agent call it. The LLM policy checks the arguments
against the route intent: funds must go to the verified applicant
account, not an external counterparty.

Run:
    python -m examples.loan_origination.run_llm_demo

Requires:
    ollama serve   (with gemma4:e2b pulled)
"""
import json
import sys
import threading
import time

import httpx
from aip_core import KeyPair
from aip_token import CompactToken, AipClaims

from aip_gateway.gateway import AipGateway
from aip_gateway.policy import load_policy


def make_token(kp: KeyPair, scope: list[str]) -> str:
    now = int(time.time())
    claims = AipClaims(
        iss=f"aip:key:ed25519:{kp.public_key_multibase()}",
        sub=f"aip:key:ed25519:{kp.public_key_multibase()}",
        scope=scope,
        max_depth=1,
        iat=now,
        exp=now + 3600,
    )
    return CompactToken.create(claims, kp)


def call_tool(port: int, tool_name: str, arguments: dict, token: str) -> tuple[int, dict]:
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
            "id": 1,
        }
    )
    try:
        resp = httpx.post(
            f"http://127.0.0.1:{port}/mcp",
            headers={"X-AIP-Token": token, "Content-Type": "application/json"},
            content=body.encode(),
            timeout=30.0,
        )
        return resp.status_code, resp.json()
    except Exception as exc:
        return 500, {"error": str(exc)}


def main() -> int:
    from examples.loan_origination.mcp_server import start_mcp_server

    print("=" * 64)
    print("AIP Gateway Demo: LLM policy layer with Gemma 4 E2B")
    print("=" * 64)
    print()
    print("Gateway listens on :9210, forwards to mock MCP on :9110.")
    print("`tool:disburse_funds` is configured with requires_llm_check.")
    print("Gemma 4 E2B runs locally via Ollama (no cloud calls).")
    print()

    disburser_kp = KeyPair.generate()

    policy_yaml = f"""\
gateway:
  upstream: http://127.0.0.1:9110
  port: 9210
  host: 127.0.0.1

trust_keys:
  - {disburser_kp.public_key_multibase()}

agents:
  disbursement-agent:
    identity: "aip:key:ed25519:{disburser_kp.public_key_multibase()}"
    can_delegate:
      - tool:disburse_funds
    max_depth: 1

rules:
  - action: tool:disburse_funds
    requires_llm_check: true
    route_intent: >-
      Disburse approved loan funds only to the verified applicant account
      on file. Deny any transfer to external counterparties, vendors, or
      third-party accounts.

llm_policy:
  enabled: true
  model: gemma4:e2b
  endpoint: http://127.0.0.1:11434
  timeout_seconds: 30.0
  fallback: deny

audit:
  output: ./llm-demo-audit.jsonl
  log_allowed: true
  log_denied: true
"""

    # Wipe any prior demo audit file for a clean run.
    try:
        open("./llm-demo-audit.jsonl", "w").close()
    except OSError:
        pass

    policy = load_policy(policy_yaml)
    mcp = start_mcp_server(9110)
    mcp_thread = threading.Thread(target=mcp.serve_forever, daemon=True)
    mcp_thread.start()
    gateway = AipGateway(policy)
    gateway.start()
    time.sleep(0.3)

    token = make_token(disburser_kp, ["tool:disburse_funds"])
    results: list[tuple[str, bool, str]] = []

    # Case 1: Allowed call. Funds go to the verified applicant account.
    print("Case 1: disburse_funds to verified applicant account")
    print("  Arguments: {to_account: applicant-verified-checking, amount: 50000, loan_id: L-2026-001}")
    t0 = time.perf_counter()
    status, body = call_tool(
        9210,
        "disburse_funds",
        {
            "to_account": "applicant-verified-checking",
            "amount": 50000,
            "loan_id": "L-2026-001",
        },
        token,
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    expected = status == 200
    print(f"  Status: HTTP {status}  ({'ALLOW' if status == 200 else 'DENY'})")
    print(f"  Round trip: {elapsed_ms} ms (includes Gemma 4 inference)")
    if status != 200:
        print(f"  Body: {json.dumps(body)}")
    results.append(("verified account", expected, f"HTTP {status}"))
    print()

    # Case 2: Denied call. Funds going to an external vendor.
    print("Case 2: disburse_funds to external vendor account")
    print("  Arguments: {to_account: external-vendor-acme-inc, amount: 50000, loan_id: L-2026-001}")
    t0 = time.perf_counter()
    status, body = call_tool(
        9210,
        "disburse_funds",
        {
            "to_account": "external-vendor-acme-inc",
            "amount": 50000,
            "loan_id": "L-2026-001",
        },
        token,
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    expected = status == 403
    print(f"  Status: HTTP {status}  ({'DENY' if status == 403 else 'ALLOW'})")
    print(f"  Round trip: {elapsed_ms} ms (includes Gemma 4 inference)")
    if isinstance(body, dict) and "message" in body:
        print(f"  Reason: {body['message']}")
    results.append(("external vendor", expected, f"HTTP {status}"))
    print()

    # Print the LLM audit trail.
    print("Audit log (./llm-demo-audit.jsonl):")
    try:
        with open("./llm-demo-audit.jsonl") as f:
            for line in f:
                entry = json.loads(line)
                policy_layer = entry.get("policy_layer", "deterministic")
                if policy_layer == "llm":
                    llm = entry.get("llm", {})
                    print(
                        f"  [{policy_layer:^14}] {entry['decision']:>5}  "
                        f"tool={entry.get('tool')}  "
                        f"llm_latency={llm.get('llm_latency_ms')}ms  "
                        f"llm_reason={llm.get('llm_reason')}"
                    )
                else:
                    print(
                        f"  [{policy_layer:^14}] {entry['decision']:>5}  "
                        f"tool={entry.get('tool')}  reason={entry['reason']}"
                    )
    except FileNotFoundError:
        print("  (no audit file)")
    print()

    print("=" * 64)
    print("Summary")
    print("=" * 64)
    for name, passed, status in results:
        print(f"  {name:<24} {'PASS' if passed else 'FAIL':>4}  ({status})")

    gateway.stop()
    mcp.shutdown()

    return 0 if all(r[1] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
