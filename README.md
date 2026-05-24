# AIP Gateway

Drop-in policy proxy that adds verifiable delegation to MCP and A2A without rewriting your agents.

```
Before:  Agent --> MCP Server
After:   Agent --> AIP Gateway --> MCP Server
```

## Quick Start

```bash
pip install aip-gateway
aip-gateway serve --policy policy.yaml
```

Or with Docker:

```bash
docker run -v ./policy.yaml:/etc/aip-gateway/policy.yaml -p 8090:8090 sunilp/aip-gateway
```

## What It Does

The gateway sits between your agents and MCP servers. Every request is verified:

1. **Token verification** -- Ed25519 signature check against trusted keys
2. **Policy evaluation** -- agent scope, delegation depth, budget limits, workflow rules
3. **LLM policy layer** (opt-in) -- small open-weight model judges whether the call matches the route's declared intent
4. **Header injection** -- upstream gets verified caller identity (no SDK needed)
5. **Audit logging** -- every allow/deny decision in JSONL, deterministic and LLM layers tagged separately

## Policy File

```yaml
gateway:
  upstream: http://localhost:8080
  port: 8090

trust_keys:
  - z6MkYourTrustKeyHere...

agents:
  credit-scorer:
    identity: "aip:key:ed25519:zScorer..."
    can_delegate:
      - tool:check_credit
    max_depth: 0

rules:
  - action: tool:approve_loan
    requires:
      - tool:check_credit
      - tool:assess_risk
    deny_if:
      - same_actor: [credit-scorer, loan-approver]
```

## Demo: Loan Origination

```bash
cd examples/loan_origination
python run_demo.py
```

Four scenarios showing scope enforcement, prerequisite checking, and maker-checker separation:

```
Scenario 1: Valid chain          -> ALLOW (proper segregation of duties)
Scenario 2: Scope violation      -> DENY  (scorer cannot approve loans)
Scenario 3: Missing prerequisite -> DENY  (no approval without due diligence)
Scenario 4: Same-actor           -> DENY  (maker-checker separation enforced)
```

> AIP prevents an AI agent from turning credit scoring authority into loan approval authority.

## LLM Policy Layer (Gemma 4 E2B)

Some policy decisions cannot be expressed as scope checks or workflow rules.
"Disburse funds only to the verified applicant account" is one of them: the
arguments matter, the intent matters, and the answer is structurally a
classification rather than a deterministic match.

The gateway runs a small open-weight model locally (default: `gemma4:e2b`
via Ollama) as a second policy layer. Routes opt in with `requires_llm_check`
and a human-written `route_intent`. Deterministic policy runs first; only
calls that pass it are sent to the LLM. Fail-closed if the model is unreachable.

```yaml
llm_policy:
  enabled: true
  model: gemma4:e2b
  endpoint: http://127.0.0.1:11434
  timeout_seconds: 30.0
  fallback: deny

rules:
  - action: tool:disburse_funds
    requires_llm_check: true
    route_intent: >-
      Disburse approved loan funds only to the verified applicant account
      on file. Deny any transfer to external counterparties or third-party accounts.
```

Run the demo:

```bash
ollama pull gemma4:e2b
cd examples/loan_origination
python run_llm_demo.py
```

Audit log distinguishes the two layers per request:

```json
{"decision":"deny","tool":"disburse_funds","policy_layer":"llm",
 "llm":{"llm_decision":"deny",
        "llm_reason":"Disbursement is denied because the destination account is an external vendor.",
        "llm_latency_ms":4595,"llm_model":"gemma4:e2b"}}
```

Latency depends on hardware. On an Apple Silicon laptop, E2B runs each
check in roughly 4-5 seconds unquantized. This is suitable for high-stakes
infrequent calls (disbursements, escalations, irreversible side effects)
rather than every tool call. For per-call gating, quantized variants and
smaller models are the obvious next step.

## Upstream Header Enrichment

After verification, the gateway injects identity headers into forwarded requests:

```
X-AIP-Verified: true
X-AIP-Issuer: aip:key:ed25519:zOrchestrator...
X-AIP-Subject: aip:key:ed25519:zScorer...
X-AIP-Scope: tool:check_credit
X-AIP-Depth: 1
```

Your MCP server reads these without any AIP SDK dependency.

## CLI

```bash
aip-gateway serve --policy policy.yaml     # Start the proxy
aip-gateway validate --policy policy.yaml  # Check policy syntax
aip-gateway version                        # Show version
```

## Protocol

- Paper: [arXiv:2603.24775](https://arxiv.org/abs/2603.24775)
- IETF: [draft-prakash-aip-00](https://datatracker.ietf.org/doc/draft-prakash-aip/)
- Spec: [sunilprakash.com/aip/](https://sunilprakash.com/aip/)
- TypeScript SDK: [@aip-sdk on npm](https://www.npmjs.com/org/aip-sdk)
- Python SDK: [agent-identity-protocol on PyPI](https://pypi.org/project/agent-identity-protocol/)

## License

Apache 2.0
