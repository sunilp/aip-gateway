# Audit Logging

Every allow and deny decision is written as one JSON object per line (JSONL).
Records always go to **stderr**; if `audit.output` is set in the policy, each
record is also appended to that file.

## Record fields

| Field | Always present | Meaning |
|-------|----------------|---------|
| `ts` | yes | UTC timestamp, ISO 8601. |
| `decision` | yes | `"allow"` or `"deny"`. |
| `tool` | when known | The tool name from the request (omitted if none was parsed). |
| `issuer` | when known | Token `iss`. Omitted on early denials (e.g. missing/invalid token). |
| `subject` | when known | Token `sub`. Omitted on early denials. |
| `scope` | when known | Token scope, as a list. Omitted on early denials. |
| `depth` | when known | Delegation depth. |
| `request_id` | yes | Per-request UUID, matches the `X-AIP-Request-ID` forwarded header. |
| `reason` | yes | Machine reason code — e.g. `valid_token_policy_passed`, `missing_token`, `invalid_token`, `requires_not_met`. |
| `rule` | when applicable | The policy rule that caused a deny, when a `rules` entry was responsible. |

Fields that are unknown at the point of the decision are omitted rather than
written as null (an invalid-token deny, for instance, has no subject or scope).

## Example records

Allow:

```json
{"ts":"2026-01-01T12:00:00+00:00","decision":"allow","tool":"search","issuer":"aip:key:ed25519:zOrch...","subject":"aip:key:ed25519:zResearcher...","scope":["tool:search"],"depth":1,"request_id":"6f1c...","reason":"valid_token_policy_passed"}
```

Deny (out of scope):

```json
{"ts":"2026-01-01T12:00:01+00:00","decision":"deny","tool":"approve_loan","issuer":"aip:key:ed25519:zOrch...","subject":"aip:key:ed25519:zScorer...","scope":["tool:check_credit"],"depth":1,"request_id":"9a22...","reason":"tool:approve_loan not in can_delegate for credit-scorer"}
```

Deny (no token — minimal fields):

```json
{"ts":"2026-01-01T12:00:02+00:00","decision":"deny","request_id":"1b03...","reason":"missing_token"}
```

## Controlling what is logged

In the policy's `audit` section:

```yaml
audit:
  output: ./gateway-audit.jsonl
  log_allowed: true
  log_denied: true
```

- `output` — file path to append records to (in addition to stderr). Omit to
  log only to stderr.
- `log_allowed` (default `true`) — set `false` to record only denials, e.g. to
  keep a security log small.
- `log_denied` (default `true`) — set `false` to record only allows.

## Working with the log

The file is append-only JSONL, so standard tools work. A few examples with
`jq`:

```bash
# All denials and why
jq 'select(.decision=="deny") | {ts, subject, tool, reason}' gateway-audit.jsonl

# Count decisions by reason
jq -r .reason gateway-audit.jsonl | sort | uniq -c | sort -rn

# Trace one request end to end by its id
jq 'select(.request_id=="6f1c...")' gateway-audit.jsonl
```
