#!/usr/bin/env -S uv run
"""Management CLI entry point: `uv run cli.py <command> [args]`."""

from equityresearch.cli.main import app

if __name__ == "__main__":
    app()
