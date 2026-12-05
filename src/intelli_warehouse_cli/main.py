"""CLI entry point."""

from __future__ import annotations

from intelli_warehouse_cli.app import create_app

app = create_app()


if __name__ == "__main__":
    app()
