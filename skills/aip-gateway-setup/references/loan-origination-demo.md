# Loan Origination Demo

The repository ships an end-to-end example under `examples/loan_origination`
that stands up a demo MCP server and the gateway in-process, mints tokens for
four agents, and runs several scenarios through the policy engine. It is the
best way to see scope, delegation depth, prerequisite, and maker-checker
controls working together.

## Agents and roles

| Agent | Scope | Role |
|-------|-------|------|
| `loan-orchestrator` | all four tools | Root delegator |
| `credit-scorer` | `tool:check_credit` | Pulls credit data |
| `risk-assessor` | `tool:assess_risk` | Evaluates risk |
| `loan-approver` | `tool:approve_loan`, `tool:deny_loan` | Final decision |

## Scenarios

| # | Scenario | Expected | What it shows |
|---|----------|----------|---------------|
| 1 | Valid chain: scorer → assessor → approver in sequence | ALLOW | Proper segregation of duties |
| 2 | Scope violation: scorer tries to approve a loan | DENY | An agent cannot exceed `can_delegate` |
| 3 | Missing prerequisite: approver acts with no prior steps | DENY | `requires` enforces due diligence first |
| 4 | Same actor: the scorer identity used for approval | DENY | `deny_if: same_actor` enforces maker-checker |

The one-line takeaway from the demo: *AIP prevents an AI agent from turning
credit-scoring authority into loan-approval authority.*

## Run it

Run it **as a module from the repository root** so the `examples` package
resolves:

```bash
python -m examples.loan_origination.run_demo
```

The script starts a demo MCP server, mints tokens for the four agents, runs the
four scenarios, prints each allow/deny result and a summary, and writes records
to `./demo-audit.jsonl`.

> Run it with the `-m` form above, not `python examples/loan_origination/run_demo.py`.
> Invoking the file by path puts the script's own directory on `sys.path`
> instead of the repository root, so its `from examples.loan_origination…`
> imports fail with `ModuleNotFoundError: No module named 'examples'`.

## How it maps to your own policy

- Scenarios 1 and 2 correspond to the `can_delegate` scope check that the HTTP
  gateway enforces on every request.
- Scenarios 3 and 4 correspond to the `requires` and `deny_if: same_actor`
  workflow rules. As noted in [Policy Reference](policy-reference.md), these are
  evaluated against a delegation chain. The demo drives them through chain-aware
  evaluation; the plain HTTP proxy path evaluates per request without
  reconstructing the chain, so design your deployment accordingly (lean on
  scope / depth / budget for live HTTP enforcement).

Use the demo's inline policy (built in `run_demo.py`) as a worked template for
multi-agent delegation policies, adapting the agent names, identities, and tool
scopes to your own pipeline.
