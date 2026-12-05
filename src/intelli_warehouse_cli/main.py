"""CLI entry point."""

from __future__ import annotations

import typer

app = typer.Typer(no_args_is_help=True)


if __name__ == "__main__":
    app()
