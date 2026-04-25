"""CLI entry point for aip-gateway."""
from __future__ import annotations
import sys
import click
from aip_gateway import __version__


@click.group()
def cli():
    """AIP Gateway: drop-in delegation verification for MCP and A2A."""


@cli.command()
def version():
    """Show version."""
    click.echo(f"aip-gateway v{__version__}")


@cli.command()
@click.option("--policy", required=True, type=click.Path(exists=True), help="Path to policy.yaml")
@click.option("--port", default=None, type=int, help="Override gateway port")
@click.option("--upstream", default=None, help="Override upstream URL")
def serve(policy: str, port: int | None, upstream: str | None):
    """Start the gateway proxy."""
    from aip_gateway.policy import load_policy_file
    from aip_gateway.gateway import AipGateway

    p = load_policy_file(policy)
    if port:
        p.gateway_port = port
    if upstream:
        p.gateway_upstream = upstream

    click.echo(f"AIP Gateway v{__version__}")
    click.echo(f"  Upstream: {p.gateway_upstream}")
    click.echo(f"  Listening: {p.gateway_host}:{p.gateway_port}")
    click.echo(f"  Trust keys: {len(p.trust_keys)}")
    click.echo(f"  Agents: {len(p.agents)}")
    click.echo(f"  Rules: {len(p.rules)}")
    click.echo()

    gateway = AipGateway(p)
    try:
        gateway.serve_forever()
    except KeyboardInterrupt:
        click.echo("\nShutting down.")


@cli.command()
@click.option("--policy", required=True, type=click.Path(exists=True), help="Path to policy.yaml")
def validate(policy: str):
    """Validate a policy file."""
    from aip_gateway.policy import load_policy_file

    try:
        p = load_policy_file(policy)
        click.echo("Policy OK")
        click.echo(f"  Upstream: {p.gateway_upstream}")
        click.echo(f"  Port: {p.gateway_port}")
        click.echo(f"  Trust keys: {len(p.trust_keys)}")
        click.echo(f"  Agents: {', '.join(p.agents.keys())}")
        click.echo(f"  Rules: {len(p.rules)}")
    except Exception as e:
        click.echo(f"Policy error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    cli()
