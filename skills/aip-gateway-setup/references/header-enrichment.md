# Header Enrichment

After a request passes verification and policy, the gateway rewrites its headers
before forwarding upstream. This lets the MCP server trust the caller's identity
without carrying any AIP SDK or verification logic of its own.

## Stripped inbound headers

To stop a client from forging a verified identity, the gateway removes any of
these headers from the inbound request before processing (case-insensitive):

```
X-AIP-Verified
X-AIP-Issuer
X-AIP-Subject
X-AIP-Scope
X-AIP-Depth
X-AIP-Budget-USD
X-AIP-Request-ID
```

Only the gateway sets these; anything a client sends under these names is
discarded.

## Injected upstream headers

On an allowed request the gateway adds, to the forwarded request:

| Header | Value |
|--------|-------|
| `X-AIP-Verified` | `true` |
| `X-AIP-Issuer` | the token's `iss` (who issued/delegated the token) |
| `X-AIP-Subject` | the token's `sub` (the verified calling agent) |
| `X-AIP-Scope` | the token's scope, comma-joined (e.g. `tool:search,tool:fetch`) |
| `X-AIP-Depth` | the delegation depth, as a string |
| `X-AIP-Budget-USD` | present only if the token carried a budget, formatted to 2 decimals |
| `X-AIP-Request-ID` | a per-request UUID, also recorded in the audit log |

Hop-by-hop headers (`Host`, `Content-Length`, `Transfer-Encoding`) are dropped
so the HTTP client can set them correctly for the upstream call.

## Reading them upstream

The MCP server reads the headers directly. For example, to require a verified
caller and enforce a tool scope at the server (defense in depth), in Python:

```python
def handle(request):
    if request.headers.get("X-AIP-Verified") != "true":
        return error(401, "unverified")
    subject = request.headers.get("X-AIP-Subject")
    scopes = request.headers.get("X-AIP-Scope", "").split(",")
    request_id = request.headers.get("X-AIP-Request-ID")  # correlate with gateway audit log
    # ... authorize using subject / scopes ...
```

Correlate `X-AIP-Request-ID` with the `request_id` field in the gateway's
[audit log](audit-logging.md) to trace a single request end to end.
