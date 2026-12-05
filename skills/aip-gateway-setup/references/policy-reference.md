# Policy Reference

The policy is a single YAML file. It has four top-level sections: `gateway`,
`trust_keys` (required), `agents`, and `rules`, plus an optional `audit`
section. Load order and defaults below match the gateway's policy loader.

## `gateway`

Connection settings for the proxy itself.

| Field | Type | Default | Meaning |
|-------|------|---------|---------|
| `upstream` | string | `http://localhost:8080` | URL of the MCP/A2A server being protected. The inbound request path is appended to this, so a request to `/mcp` is forwarded to `<upstream>/mcp`. |
| `port` | int | `8090` | Port the gateway listens on. |
| `host` | string | `0.0.0.0` | Interface the gateway binds to. |

`--port` and `--upstream` on `aip-gateway serve` override `port` and `upstream`.

## `trust_keys`

```yaml
trust_keys:
  - zAgentOnePublicKeyMultibase
  - zAgentTwoPublicKeyMultibase
```

A **required** list with at least one entry; an empty or missing list is a
policy error. Each entry is a **raw multibase public key** — a `z`-prefixed
base58btc string, *not* the `aip:key:ed25519:` identity form. A token is
accepted only if its signature verifies against one of these keys. These are
public keys; the gateway never holds private keys.

## `agents`

A map of agent name → policy. The name is a label used in logs and in
`rules`; the `identity` is what the gateway matches a verified token's subject
against.

```yaml
agents:
  researcher:
    identity: "aip:key:ed25519:zResearcherPublicKeyMultibase"
    can_delegate:
      - tool:search
      - tool:fetch
    max_depth: 3
    max_budget_usd: 5.0
```

| Field | Type | Default | Meaning |
|-------|------|---------|---------|
| `identity` | string | `""` | The agent's AIP identity, `aip:key:ed25519:<multibase>`. Matched against the verified token's `sub`. A token whose subject matches no agent is denied (`unknown agent`). |
| `can_delegate` | list of strings | `[]` | The actions this agent may invoke, each `tool:<name>`. An action not in this list is denied. |
| `max_depth` | int | `10` | Maximum delegation depth the token may carry. See the note below — `0` does **not** mean "no delegation." |
| `max_budget_usd` | float | unset | If set, and the token carries a `budget_usd` claim, a token budget above this value is denied. If either side is unset, budget is not checked. |

### Note: `max_depth: 0` is special

`max_depth` is compared against the delegation depth carried by the token:
a token depth greater than the limit is denied. But a value of `0` is **not**
treated as "forbid delegation." When an agent's `max_depth` is `0`, the gateway
substitutes the **largest `max_depth` among all agents** in the policy. To
impose a real limit, set a positive number (e.g. `max_depth: 1` for a single
hop). Do not rely on `0` to lock an agent down.

## `rules`

Action-scoped workflow constraints, evaluated after scope/depth/budget pass.

```yaml
rules:
  - action: tool:approve_loan
    requires:
      - tool:check_credit
      - tool:assess_risk
    deny_if:
      - same_actor: [credit-scorer, loan-approver]
```

| Field | Type | Meaning |
|-------|------|---------|
| `action` | string | The `tool:<name>` this rule applies to. Only rules whose `action` equals the requested action are considered. |
| `requires` | list of strings | Actions that must already be present in the delegation chain before this action is allowed. A missing prerequisite denies with `requires_not_met`. |
| `deny_if` | list of maps | Deny conditions. Supported: `same_actor: [roleA, roleB]` — deny if the two named agents resolve to the **same** identity (maker-checker / segregation-of-duties). |

### Note: how `rules` are evaluated (important)

`requires` and `deny_if: same_actor` are evaluated against a **delegation
chain** — the ordered list of prior actions and the actors who performed them.
The bundled [loan origination demo](loan-origination-demo.md) exercises these
rules by evaluating the policy with a reconstructed chain, and this is where
`requires` / `same_actor` behave as the table above describes.

In the current gateway version the per-request HTTP path evaluates each request
on its own, without reconstructing the chain from the token. The practical
consequences:

- A `same_actor` condition has no chain to compare, so it will not fire on the
  HTTP path.
- A `requires` list is checked against an empty chain, so **every** request for
  an action that has a `requires` rule is treated as missing its prerequisites
  and denied.

Therefore: on the HTTP proxy, rely on `can_delegate` (scope), `max_depth`, and
`max_budget_usd` for enforcement, and treat `requires` / `deny_if` as policy you
exercise through chain-aware evaluation (as the demo does). Do **not** add a
`requires` rule to an action you expect to serve over plain HTTP, or it will
always be denied. Check the project CHANGELOG for when full chain
reconstruction lands on the HTTP path.

## `audit`

Optional. Controls the audit log. See [Audit Logging](audit-logging.md).

```yaml
audit:
  output: ./gateway-audit.jsonl   # also append records to this file
  log_allowed: true               # default true
  log_denied: true                # default true
```

| Field | Type | Default | Meaning |
|-------|------|---------|---------|
| `output` | string | unset | File path to append JSONL records to. Records always also go to stderr. |
| `log_allowed` | bool | `true` | Record `allow` decisions. |
| `log_denied` | bool | `true` | Record `deny` decisions. |
