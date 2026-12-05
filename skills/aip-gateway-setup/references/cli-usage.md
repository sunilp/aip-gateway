# CLI Usage

The `aip-gateway` command is installed by `pip install aip-gateway`. It has
three subcommands.

## `aip-gateway serve`

Start the proxy and block, serving requests until interrupted.

```bash
aip-gateway serve --policy policy.yaml
```

| Option | Required | Default | Meaning |
|--------|----------|---------|---------|
| `--policy PATH` | yes | — | Path to the policy YAML. Must exist. |
| `--port INT` | no | from policy (`8090`) | Override the listen port. |
| `--upstream URL` | no | from policy | Override the upstream URL. |

On startup it prints the effective upstream, listen address, and the counts of
trust keys, agents, and rules, then serves. `Ctrl-C` shuts it down cleanly.

## `aip-gateway validate`

Parse and check a policy without starting the server. Use it in CI or before a
deploy.

```bash
aip-gateway validate --policy policy.yaml
```

| Option | Required | Meaning |
|--------|----------|---------|
| `--policy PATH` | yes | Path to the policy YAML. Must exist. |

On success it prints `Policy OK` with the parsed upstream, port, trust-key
count, agent names, and rule count, and exits `0`. On a parse or schema error
it prints `Policy error: <detail>` to stderr and exits `1`.

## `aip-gateway version`

```bash
aip-gateway version
```

Prints `aip-gateway v<version>`.

## Docker

An image is published as `sunilp/aip-gateway`. Mount your policy and expose the
port:

```bash
docker run \
  -v ./policy.yaml:/etc/aip-gateway/policy.yaml \
  -p 8090:8090 \
  sunilp/aip-gateway
```

Inside the container the gateway reads `/etc/aip-gateway/policy.yaml`. Because
the gateway forwards to its `upstream`, set `upstream` to a host the container
can reach — for an MCP server running on the Docker host, use
`host.docker.internal` (or the appropriate container network address) rather
than `localhost`.

## docker-compose

The repository ships a `docker-compose.yaml` that builds the gateway and a demo
MCP server from source, maps ports `9200` (gateway) and `9100` (MCP server),
and mounts a policy into the gateway container at
`/etc/aip-gateway/policy.yaml`.

Before running it, provide the policy file the compose `volumes:` entry points
at (and adjust that path to your own `policy.yaml` if needed), then:

```bash
docker compose up
```

Make sure the policy's `port` matches the port the compose file publishes, and
that `upstream` points at a host the gateway container can reach (for the
bundled MCP server, the compose service name / its mapped address — not
`localhost`).
