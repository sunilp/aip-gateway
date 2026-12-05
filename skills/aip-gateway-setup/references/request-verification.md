# Request Verification

What the gateway does with every inbound request, in order. Any failure stops
the pipeline, returns a JSON error, and writes a `deny` audit record.

## 1. Extract the token

The gateway reads the AIP token from the request (MCP requests carry it in the
`X-AIP-Token` header; A2A requests carry it in the task metadata as
`aip_token`). If no token is present the request is denied.

- **Deny:** HTTP `401`, error `missing_token`.

## 2. Verify the signature

The token is verified as a compact (JWT-style) Ed25519 token against each key
in `trust_keys` until one succeeds. If none verifies the token, the request is
denied.

- **Deny:** HTTP `401`, error `invalid_token`.

A verified token yields its claims: `iss` (issuer), `sub` (subject — the
calling agent's identity), `scope`, delegation depth, and an optional
`budget_usd`.

## 3. Parse the request body into an action

The body is parsed by content type and shape:

- **MCP (JSON-RPC):** a body with a `jsonrpc` field and `method: "tools/call"`
  yields the tool name from `params.name`, producing the action
  `tool:<name>`.
- **A2A:** a body with a `task` field yields the task id and any
  `metadata.aip_token`.
- Any other method, non-JSON body, or unparseable body yields no action, and
  the policy's action check in step 4 is skipped (the request is still
  token-verified and forwarded).

## 4. Evaluate policy

When an action was parsed, the gateway evaluates it against the policy for the
token's subject, in this order. The first failing check denies the request with
HTTP `403`, error `policy_denied`, and a specific `reason`:

1. **Known agent** — the subject must match an agent's `identity`.
   - Deny reason: `unknown agent: <subject>`.
2. **Scope** — the action must be in that agent's `can_delegate`.
   - Deny reason: `<action> not in can_delegate for <agent>`.
3. **Depth** — the token's delegation depth must not exceed the agent's
   effective `max_depth` (see the `max_depth: 0` note in
   [Policy Reference](policy-reference.md)).
   - Deny reason: `depth <n> exceeds max_depth <m> for <agent>`.
4. **Budget** — if both the agent's `max_budget_usd` and the token's
   `budget_usd` are set, the token budget must not exceed the limit.
   - Deny reason: `budget $<x> exceeds max_budget_usd $<y> for <agent>`.
5. **Rules** — `requires` and `deny_if` for a matching `action`. See the
   evaluation note in [Policy Reference](policy-reference.md): over the HTTP
   path these are evaluated against an empty chain, so `requires` denies with
   `requires_not_met` and `same_actor` does not fire. Possible deny reasons:
   `requires_not_met: <actions> missing from chain`,
   `same_actor: <roleA> and <roleB> are the same identity`.

## 5. Forward to upstream

On allow, the gateway strips any client-supplied `X-AIP-*` headers (to prevent
spoofing), injects verified identity headers (see
[Header Enrichment](header-enrichment.md)), and forwards the original body and
method to `<upstream><path>`. The upstream response is relayed back to the
client. If the upstream cannot be reached, the gateway returns HTTP `502`,
error `bad_gateway`.

## Error response shape

Every denial (and the bad-gateway case) returns JSON:

```json
{ "error": "<reason_code>", "message": "<human-readable detail>" }
```
