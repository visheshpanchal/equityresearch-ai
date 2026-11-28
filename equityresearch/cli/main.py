"""Management CLI: database, vector store, ingestion, evals."""

import asyncio
import json
from datetime import date, datetime
from pathlib import Path
from typing import Annotated

import typer
from alembic.config import Config
from rich.console import Console

from equityresearch.config import ROOT_DIR, get_settings

app = typer.Typer(help="EquityResearch AI management CLI.", no_args_is_help=True)
db_app = typer.Typer(help="Postgres / Alembic.", no_args_is_help=True)
vector_app = typer.Typer(help="Qdrant vector store.", no_args_is_help=True)
ingest_app = typer.Typer(help="Pull and preprocess data.", no_args_is_help=True)
eval_app = typer.Typer(help="Benchmarks and evals.", no_args_is_help=True)
app.add_typer(db_app, name="db")
app.add_typer(vector_app, name="vector")
app.add_typer(ingest_app, name="ingest")
app.add_typer(eval_app, name="eval")

console = Console()


def _alembic_config() -> Config:

    return Config(str(ROOT_DIR / "alembic.ini"))


@db_app.command("upgrade")
def db_upgrade(revision: str = "head") -> None:
    """Apply migrations up to REVISION."""
    from alembic import command

    command.upgrade(_alembic_config(), revision)


@db_app.command("downgrade")
def db_downgrade(revision: str = "-1") -> None:
    """Roll back to REVISION."""
    from alembic import command

    command.downgrade(_alembic_config(), revision)


@db_app.command("revision")
def db_revision(
    message: Annotated[str, typer.Option("-m", "--message")],
    autogenerate: bool = True,
) -> None:
    """Create a new migration."""
    from alembic import command

    command.revision(_alembic_config(), message=message, autogenerate=autogenerate)


@db_app.command("check")
def db_check() -> None:
    """Check the Postgres connection."""
    from sqlalchemy import text

    from equityresearch.db import get_engine

    async def _run() -> None:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))

    asyncio.run(_run())
    console.print("[green]postgres ok[/green]")


@vector_app.command("init")
def vector_init() -> None:
    """Create the Qdrant collection if missing."""
    from equityresearch.vectorstore import ensure_collection

    created = asyncio.run(ensure_collection())
    name = get_settings().qdrant_collection
    console.print(f"collection {name!r} {'created' if created else 'exists'}")


@vector_app.command("info")
def vector_info() -> None:
    """Show Qdrant collections."""
    from equityresearch.vectorstore import get_qdrant_client

    resp = asyncio.run(get_qdrant_client().get_collections())
    for c in resp.collections:
        console.print(c.name)


@ingest_app.command("prices")
def ingest_prices(
    tickers: list[str],
    start: Annotated[datetime | None, typer.Option(formats=["%Y-%m-%d"])] = None,
    end: Annotated[datetime | None, typer.Option(formats=["%Y-%m-%d"])] = None,
    provider: str | None = None,
) -> None:
    """Fetch price history for TICKERS."""
    from equityresearch.providers import get_market_data_provider

    md = get_market_data_provider(provider)
    s: date | None = start.date() if start else None
    e: date | None = end.date() if end else None
    for ticker in tickers:
        bars = md.get_price_history(ticker, start=s, end=e)
        console.print(f"{ticker}: {len(bars)} bars")



@ingest_app.command("docs")
def ingest_docs(path: Path, recursive: bool = True) -> None:
    """Extract documents at PATH to markdown."""
    from equityresearch.rag import extract_documents

    docs = extract_documents(path, recursive=recursive)
    for doc in docs:
        console.print(f"{doc.metadata.title or '?'}: {len(doc.markdown)} chars")



@eval_app.command("run")
def eval_run(
    dataset: Annotated[Path | None, typer.Option(help="JSONL dataset.")] = None,
    output: Path | None = None,
) -> None:
    """Run the benchmark on DATASET with a placeholder target."""
    from equityresearch.evals import load_dataset, run_benchmark
    from equityresearch.evals.metrics import ContainsReference

    dataset = dataset or get_settings().evals_dir / "datasets" / "sample.jsonl"
    cases = load_dataset(dataset)
    # TODO: replace echo target with the research agent.
    results, summary = run_benchmark(cases, lambda c: c.question, [ContainsReference()])
    console.print_json(json.dumps(summary))
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            "\n".join(r.model_dump_json() for r in results), encoding="utf-8"
        )


if __name__ == "__main__":
    app()
