---
name: aip-gateway-setup
metadata:
  version: "1.0.0"
  category: Security
description: >-
  Deploys and configures the AIP Gateway, a drop-in policy proxy that adds
  verifiable delegation to MCP and A2A servers. Use when you need to put
  identity verification, scope enforcement, delegation-depth limits, budget
  limits, or an audit trail in front of an MCP server without modifying the
  agents or the server.
---

# AIP Gateway Setup

The AIP Gateway is a reverse proxy that sits between agents and an MCP (or A2A)
server and verifies every request before forwarding it:

```
Before:  Agent ─────────────────────────────▶ MCP Server
After:   Agent ──▶ AIP Gateway ──(verified)──▶ MCP Server
```

On each request the gateway verifies the caller's AIP token (Ed25519 signature
against a set of trusted keys), evaluates the request against a YAML policy
(agent scope, delegation depth, budget), injects verified identity headers into
the forwarded request, and writes an allow/deny record to a JSONL audit log.
The upstream MCP server reads the injected headers and needs no AIP SDK of its
own.

Use this skill to install the gateway, author a policy, verify it, run it, and
confirm that identity is being enforced.

## Prerequisites

- Python 3.11 or newer.
- One or more AIP agent identities. Each identity is an Ed25519 key pair; the
  gateway is configured with the agents' **public** keys. See step 2 for how to
  generate one, or use identities already minted by the `agent-identity-protocol`
  / `aip-agents` SDK.

## Setup and Basic Usage

1.  **Install the gateway:**

    ```bash
    pip install aip-gateway
    ```

    Verify the install:

    ```bash
    aip-gateway version
    ```

2.  **Obtain each agent's public key and identity string.**

    `trust_keys` take the raw multibase public key (a `z…` base58btc string).
    An agent's `identity` is that same key prefixed with `aip:key:ed25519:`.
    Generate a key pair and print both forms:

    ```bash
    python3 -c "
    from aip_core import KeyPair
    kp = KeyPair.generate()
    mb = kp.public_key_multibase()
    print('trust_key:', mb)
    print('identity :', 'aip:key:ed25519:' + mb)
    print('private  :', kp.private_key_bytes().hex())  # give this to the agent; never to the gateway
    "
    ```

    The gateway only ever holds public keys. Keep the private key with the agent
    that mints tokens.

3.  **Write a policy file** named `policy.yaml`. The minimum is a `gateway`
    section, at least one `trust_keys` entry, and the agents you want to allow:

    ```yaml
    gateway:
      upstream: http://localhost:8080   # the MCP server you are protecting
      port: 8090                        # port the gateway listens on
      host: 0.0.0.0

    trust_keys:
      - zReplaceWithAgentPublicKeyMultibase

    agents:
      researcher:
        identity: "aip:key:ed25519:zReplaceWithAgentPublicKeyMultibase"
        can_delegate:
          - tool:search
          - tool:fetch
        max_depth: 3
        max_budget_usd: 5.0
    ```

    An action is named `tool:<name>` and must appear in that agent's
    `can_delegate` list or the request is denied. See
    [Policy Reference](references/policy-reference.md) for every field, its
    default, and important behavior notes (including how `max_depth: 0` is
    treated and how workflow `rules` are evaluated).

4.  **Validate the policy** before serving:

    ```bash
    aip-gateway validate --policy policy.yaml
    ```

    This prints the parsed upstream, port, trust-key count, agent names, and
    rule count, or exits non-zero with a `Policy error:` message.

5.  **Run the gateway:**

    ```bash
    aip-gateway serve --policy policy.yaml
    ```

    Override the port or upstream without editing the file using
    `--port` / `--upstream`. See [CLI Usage](references/cli-usage.md) for all
    flags and for running under Docker / docker-compose.

6.  **Send requests through the gateway.** Point your MCP client at the gateway
    instead of the MCP server, and carry the AIP token in the `X-AIP-Token`
    header:

    ```bash
    curl -sS http://localhost:8090/mcp \
      -H "X-AIP-Token: <compact-aip-token>" \
      -H "Content-Type: application/json" \
      --data '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"search"},"id":1}'
    ```

    A verified, in-scope request is forwarded upstream with
    `X-AIP-Verified: true` and the caller's identity headers added (see
    [Header Enrichment](references/header-enrichment.md)). A request with no
    token, a bad signature, or an out-of-scope tool is rejected with a JSON
    error and recorded in the audit log (see
    [Request Verification](references/request-verification.md) and
    [Audit Logging](references/audit-logging.md)).

## Reference

- [Policy Reference](references/policy-reference.md) — every policy field,
  defaults, scope/depth/budget semantics, and workflow `rules`
  (`requires`, `deny_if: same_actor`).
- [CLI Usage](references/cli-usage.md) — `serve`, `validate`, `version`, their
  flags, and Docker / docker-compose deployment.
- [Request Verification](references/request-verification.md) — the exact
  verification pipeline, how MCP and A2A bodies are parsed into actions, the
  evaluation order, and every deny reason with its HTTP status.
- [Header Enrichment](references/header-enrichment.md) — the verified identity
  headers injected upstream and the spoofed headers stripped from inbound
  requests.
- [Audit Logging](references/audit-logging.md) — the JSONL record format,
  where records are written, and the `audit` toggles.
- [Loan Origination Demo](references/loan-origination-demo.md) — the bundled
  end-to-end example showing scope enforcement, prerequisite checking, and
  maker-checker separation.

## Related

- **Protocol:** Agent Identity Protocol — [arXiv:2603.24775](https://arxiv.org/abs/2603.24775),
  [IETF draft-prakash-aip](https://datatracker.ietf.org/doc/draft-prakash-aip/),
  [spec](https://sunilprakash.com/aip/).
- **SDKs for minting and delegating tokens:**
  [agent-identity-protocol (PyPI)](https://pypi.org/project/agent-identity-protocol/),
  [@aip-sdk (npm)](https://www.npmjs.com/org/aip-sdk).
