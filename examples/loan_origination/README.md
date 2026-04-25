# Loan Origination Demo

Demonstrates AIP Gateway enforcing delegation controls on a loan origination pipeline.

## Agents

| Agent | Scope | Role |
|-------|-------|------|
| loan-orchestrator | all tools | Root delegator |
| credit-scorer | check_credit | Pulls credit data |
| risk-assessor | assess_risk | Evaluates risk |
| loan-approver | approve_loan, deny_loan | Final decision |

## Scenarios

1. **Valid chain** -- scorer, assessor, approver in sequence. Allowed.
2. **Scope violation** -- scorer tries to approve. Denied.
3. **Missing prerequisite** -- approver without prior steps. Denied.
4. **Same-actor** -- scorer identity used for approval. Denied.

## Run

```bash
python -m examples.loan_origination.run_demo
```

Or from repo root:
```bash
python examples/loan_origination/run_demo.py
```
