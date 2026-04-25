# Changelog

## 0.1.0 (2026-04-25)

Initial release.

- HTTP reverse proxy with AIP token verification
- YAML policy engine: agent scopes, delegation depth, budget limits
- Workflow rules: requires (prerequisite actions), deny_if same_actor (separation of duties)
- MCP JSON-RPC request parsing (extracts tool names)
- A2A task metadata token extraction
- Header injection: upstream gets verified identity without AIP SDK
- Spoofed header stripping (X-AIP-Verified, X-AIP-Issuer, etc.)
- Structured JSONL audit logging
- CLI: serve, validate, version commands
- Dockerfile and docker-compose
- Loan origination demo with 4 scenarios
