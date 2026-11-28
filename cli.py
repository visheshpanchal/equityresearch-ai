"""Management CLI entry point: `uv run cli.py <command> [args]`."""

from equityresearch.cli.main import app

if __name__ == "__main__":
    app(prog_name="cli.py")
