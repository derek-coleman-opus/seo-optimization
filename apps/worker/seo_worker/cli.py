"""CLI for running pipeline steps on demand (``python -m seo_worker.cli <cmd>``)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable

import click
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import get_settings
from seo_core.db.base import get_engine, get_sessionmaker
from seo_core.db.schema import create_all
from seo_worker import jobs


def _run(work: Callable[[AsyncSession], Awaitable[dict]]) -> dict:
    async def runner() -> dict:
        engine = get_engine()
        await create_all(engine)  # ensure schema exists for convenience
        maker = get_sessionmaker()
        async with maker() as session:
            try:
                result = await work(session)
                await session.commit()
            except Exception:
                await session.rollback()
                raise
        await engine.dispose()
        return result

    return asyncio.run(runner())


def _echo(result: dict) -> None:
    click.echo(json.dumps(result, indent=2, default=str))


@click.group()
def cli() -> None:
    """SEO optimization worker commands."""


@cli.command("ingest-inventory")
def ingest_inventory() -> None:
    _echo(_run(jobs.ingest_inventory))


@cli.command("ingest-metrics")
def ingest_metrics() -> None:
    _echo(_run(jobs.ingest_metrics))


@cli.command("ingest-rankings")
def ingest_rankings() -> None:
    _echo(_run(jobs.ingest_rankings))


@cli.command("ingest-all")
def ingest_all() -> None:
    _echo(_run(jobs.ingest_all))


@cli.command("run-flagging")
def run_flagging() -> None:
    _echo(_run(jobs.run_flagging))


@cli.command("generate-suggestions")
@click.option("--limit", type=int, default=None, help="Max pages to generate for.")
def generate_suggestions(limit: int | None) -> None:
    _echo(_run(lambda s: jobs.generate_suggestions(s, limit=limit)))


def _page_ids(value: str) -> list[int]:
    return [int(x) for x in value.split(",") if x.strip()]


@cli.command("optimize-estimate")
@click.option("--page-ids", required=True, help="Comma-separated page ids.")
def optimize_estimate(page_ids: str) -> None:
    """Estimate the cost (DataForSEO + LLM) of optimizing the given pages."""
    from seo_core.suggestions.generate import estimate_optimization

    _echo(_run(lambda s: estimate_optimization(s, _page_ids(page_ids))))


@cli.command("optimize")
@click.option("--page-ids", required=True, help="Comma-separated page ids.")
def optimize(page_ids: str) -> None:
    """Research competitors + generate AEO suggestions for the given pages (on-demand)."""
    from seo_core.suggestions.generate import optimize_pages

    _echo(_run(lambda s: optimize_pages(s, _page_ids(page_ids))))


@cli.command("apply-webflow")
@click.option("--suggestion-id", type=int, required=True)
@click.option("--user", default="cli@opus.pro")
def apply_webflow(suggestion_id: int, user: str) -> None:
    """Stage an approved suggestion to Webflow (does not publish)."""
    from seo_core.publish.service import apply_to_webflow

    async def work(s):
        push = await apply_to_webflow(s, suggestion_id, user=user)
        return {"push_id": push.id, "status": push.status, "fields": list(push.fields or {})}

    _echo(_run(work))


@cli.command("smoke-claude")
def smoke_claude() -> None:
    """Live smoke test: a real Anthropic batch over a few seeded pages."""
    if not get_settings().anthropic_api_key:
        raise click.ClickException("ANTHROPIC_API_KEY is not set; cannot run a live smoke test.")
    _echo(_run(lambda s: jobs.generate_suggestions(s, limit=5)))


if __name__ == "__main__":
    cli()
