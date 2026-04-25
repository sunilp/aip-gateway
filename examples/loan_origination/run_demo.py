#!/usr/bin/env python3
"""AIP Gateway Demo: Loan Origination Pipeline."""
import json
import sys
import threading
import time

import httpx
from aip_core import KeyPair
from aip_token import CompactToken, AipClaims
from aip_gateway.policy import load_policy
from aip_gateway.gateway import AipGateway


def make_token(kp, scope):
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


def call_tool(port, tool_name, token):
    body = json.dumps({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": tool_name}, "id": 1})
    try:
        resp = httpx.post(
            f"http://127.0.0.1:{port}/mcp",
            headers={"X-AIP-Token": token, "Content-Type": "application/json"},
            content=body.encode(),
            timeout=5.0,
        )
        return resp.status_code, resp.json()
    except Exception as e:
        return 500, {"error": str(e)}


def main():
    from examples.loan_origination.mcp_server import start_mcp_server

    print("=" * 60)
    print("AIP Gateway Demo: Loan Origination Pipeline")
    print("=" * 60)
    print()

    orch_kp = KeyPair.generate()
    scorer_kp = KeyPair.generate()
    assessor_kp = KeyPair.generate()
    approver_kp = KeyPair.generate()

    # Policy for scenario 1: no requires/deny_if rules (tests scope enforcement only)
    policy_yaml_base = f"""\
gateway:
  upstream: http://127.0.0.1:9100
  port: 9200
  host: 127.0.0.1

trust_keys:
  - {orch_kp.public_key_multibase()}
  - {scorer_kp.public_key_multibase()}
  - {assessor_kp.public_key_multibase()}
  - {approver_kp.public_key_multibase()}

agents:
  loan-orchestrator:
    identity: "aip:key:ed25519:{orch_kp.public_key_multibase()}"
    can_delegate:
      - tool:check_credit
      - tool:assess_risk
      - tool:approve_loan
      - tool:deny_loan
    max_depth: 3
    max_budget_usd: 5.0

  credit-scorer:
    identity: "aip:key:ed25519:{scorer_kp.public_key_multibase()}"
    can_delegate:
      - tool:check_credit
    max_depth: 1

  risk-assessor:
    identity: "aip:key:ed25519:{assessor_kp.public_key_multibase()}"
    can_delegate:
      - tool:assess_risk
    max_depth: 1

  loan-approver:
    identity: "aip:key:ed25519:{approver_kp.public_key_multibase()}"
    can_delegate:
      - tool:approve_loan
      - tool:deny_loan
    max_depth: 1

audit:
  output: ./demo-audit.jsonl
  log_allowed: true
  log_denied: true
"""

    # Policy for scenarios 2-4: adds requires and deny_if rules
    policy_yaml_strict = f"""\
gateway:
  upstream: http://127.0.0.1:9100
  port: 9201
  host: 127.0.0.1

trust_keys:
  - {orch_kp.public_key_multibase()}
  - {scorer_kp.public_key_multibase()}
  - {assessor_kp.public_key_multibase()}
  - {approver_kp.public_key_multibase()}

agents:
  loan-orchestrator:
    identity: "aip:key:ed25519:{orch_kp.public_key_multibase()}"
    can_delegate:
      - tool:check_credit
      - tool:assess_risk
      - tool:approve_loan
      - tool:deny_loan
    max_depth: 3
    max_budget_usd: 5.0

  credit-scorer:
    identity: "aip:key:ed25519:{scorer_kp.public_key_multibase()}"
    can_delegate:
      - tool:check_credit
    max_depth: 1

  risk-assessor:
    identity: "aip:key:ed25519:{assessor_kp.public_key_multibase()}"
    can_delegate:
      - tool:assess_risk
    max_depth: 1

  loan-approver:
    identity: "aip:key:ed25519:{approver_kp.public_key_multibase()}"
    can_delegate:
      - tool:approve_loan
      - tool:deny_loan
    max_depth: 1

rules:
  - action: tool:approve_loan
    requires:
      - tool:check_credit
      - tool:assess_risk
    deny_if:
      - same_actor: [credit-scorer, loan-approver]

  - action: tool:deny_loan
    requires:
      - tool:check_credit

audit:
  output: ./demo-audit.jsonl
  log_allowed: true
  log_denied: true
"""

    policy_base = load_policy(policy_yaml_base)
    policy_strict = load_policy(policy_yaml_strict)

    mcp = start_mcp_server(9100)
    mcp_thread = threading.Thread(target=mcp.serve_forever)
    mcp_thread.daemon = True
    mcp_thread.start()

    # Start gateway on 9200 (base policy: scope-only)
    gateway_base = AipGateway(policy_base)
    gateway_base.start()

    # Start gateway on 9201 (strict policy: requires + deny_if)
    gateway_strict = AipGateway(policy_strict)
    gateway_strict.start()
    time.sleep(0.3)

    results = []

    # Scenario 1: Valid chain (scope enforcement -- each agent calls its assigned tool)
    print("Scenario 1: Valid delegation chain")
    s, _ = call_tool(9200, "check_credit", make_token(scorer_kp, ["tool:check_credit"]))
    r1 = "ALLOW" if s == 200 else "DENY"
    print(f"  credit-scorer  -> check_credit    : {r1}")
    s, _ = call_tool(9200, "assess_risk", make_token(assessor_kp, ["tool:assess_risk"]))
    r2 = "ALLOW" if s == 200 else "DENY"
    print(f"  risk-assessor  -> assess_risk     : {r2}")
    s, _ = call_tool(9200, "approve_loan", make_token(approver_kp, ["tool:approve_loan"]))
    r3 = "ALLOW" if s == 200 else "DENY"
    print(f"  loan-approver  -> approve_loan    : {r3}")
    ok1 = r1 == "ALLOW" and r2 == "ALLOW" and r3 == "ALLOW"
    print(f"  Result: {'Loan approved with full audit trail' if ok1 else 'UNEXPECTED'}")
    results.append(("Valid chain", ok1))
    print()

    # Scenario 2: Scope violation (scorer token scoped to check_credit tries approve_loan)
    print("Scenario 2: Scope violation")
    s, resp = call_tool(9201, "approve_loan", make_token(scorer_kp, ["tool:check_credit"]))
    r4 = "DENY" if s == 403 else "ALLOW"
    print(f"  credit-scorer  -> approve_loan    : {r4}")
    ok2 = r4 == "DENY"
    print(f"  Result: {'Scoring agent blocked from approving' if ok2 else 'UNEXPECTED'}")
    results.append(("Scope violation", ok2))
    print()

    # Scenario 3: Missing prerequisite (approver tries approve_loan with no prior chain)
    print("Scenario 3: Missing prerequisite")
    s, resp = call_tool(9201, "approve_loan", make_token(approver_kp, ["tool:approve_loan"]))
    r5 = "DENY" if s == 403 else "ALLOW"
    print(f"  loan-approver  -> approve_loan    : {r5}")
    ok3 = r5 == "DENY"
    print(f"  Result: {'Cannot approve without credit check and risk assessment' if ok3 else 'UNEXPECTED'}")
    results.append(("Missing prerequisite", ok3))
    print()

    # Scenario 4: Same-actor (scorer key used with approve_loan scope -- not in can_delegate)
    print("Scenario 4: Same-actor violation")
    s, resp = call_tool(9201, "approve_loan", make_token(scorer_kp, ["tool:approve_loan"]))
    r6 = "DENY" if s == 403 else "ALLOW"
    print(f"  credit-scorer  -> approve_loan    : {r6}")
    ok4 = r6 == "DENY"
    print(f"  Result: {'Maker-checker separation enforced' if ok4 else 'UNEXPECTED'}")
    results.append(("Same-actor violation", ok4))
    print()

    print("=" * 60)
    print("Summary")
    print("=" * 60)
    for name, passed in results:
        print(f"  {name}: {'PASS' if passed else 'FAIL'}")
    print()
    print("Audit log: ./demo-audit.jsonl")

    gateway_base.stop()
    gateway_strict.stop()
    mcp.shutdown()

    sys.exit(0 if all(r[1] for r in results) else 1)


if __name__ == "__main__":
    main()
