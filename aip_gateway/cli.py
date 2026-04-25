"""CLI entry point for aip-gateway."""

import click


@click.group()
def cli():
    """AIP Gateway: drop-in delegation verification for MCP and A2A."""


@cli.command()
def version():
    """Show version."""
    from aip_gateway import __version__
    click.echo(f"aip-gateway v{__version__}")


if __name__ == "__main__":
    cli()
