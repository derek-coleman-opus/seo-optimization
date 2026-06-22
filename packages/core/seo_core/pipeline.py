"""Pipeline orchestration — thin functions over the core services, used by the
worker (CLI + scheduler) and the API's admin endpoints. Each takes a session and
returns a summary dict."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import Settings, get_settings
from seo_core.db.models import Page
from seo_core.flagging.service import run_flagging as _run_flagging
from seo_core.ingestion.factory import build_clients
from seo_core.ingestion.upserts import upsert_metrics, upsert_pages, upsert_query_metrics
from seo_core.suggestions.generate import generate_for_open_flags as _generate

METRICS_DEFAULT_LOOKBACK_DAYS = 35
LATE_DATA_TAIL_DAYS = 3


async def _canonical_urls(session: AsyncSession) -> list[str]:
    return list((await session.execute(select(Page.canonical_url))).scalars().all())


async def ingest_inventory(session: AsyncSession, settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    clients = build_clients(settings)
    pages = await clients.webflow.list_pages()
    return await upsert_pages(session, pages, settings)


async def ingest_metrics(
    session: AsyncSession,
    settings: Settings | None = None,
    start: date | None = None,
    end: date | None = None,
) -> dict:
    """GSC + GA4 daily metrics, plus GSC per-query metrics for known pages."""
    settings = settings or get_settings()
    end = end or (date.today() - timedelta(days=1))
    start = start or (end - timedelta(days=METRICS_DEFAULT_LOOKBACK_DAYS))
    clients = build_clients(settings)

    gsc_pages = await clients.gsc.fetch_page_metrics(start, end)
    r_gsc = await upsert_metrics(session, gsc_pages, settings)

    ga4_pages = await clients.ga4.fetch_page_metrics(start, end)
    r_ga4 = await upsert_metrics(session, ga4_pages, settings)

    urls = await _canonical_urls(session)
    queries = await clients.gsc.fetch_query_metrics(start, end, urls)
    r_q = await upsert_query_metrics(session, queries, settings)

    return {
        "range": [start.isoformat(), end.isoformat()],
        "gsc": r_gsc,
        "ga4": r_ga4,
        "queries": r_q,
    }


async def ingest_rankings(
    session: AsyncSession, settings: Settings | None = None, as_of: date | None = None
) -> dict:
    settings = settings or get_settings()
    as_of = as_of or (date.today() - timedelta(days=1))
    clients = build_clients(settings)
    urls = await _canonical_urls(session)
    records = await clients.semrush.fetch_url_metrics(urls, as_of)
    return await upsert_metrics(session, records, settings)


async def ingest_all(session: AsyncSession, settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    inv = await ingest_inventory(session, settings)
    metrics = await ingest_metrics(session, settings)
    rankings = await ingest_rankings(session, settings)
    return {"inventory": inv, "metrics": metrics, "rankings": rankings}


async def run_flagging(
    session: AsyncSession, settings: Settings | None = None, as_of: date | None = None
) -> dict:
    return await _run_flagging(session, as_of)


async def generate_suggestions(
    session: AsyncSession, settings: Settings | None = None, limit: int | None = None
) -> dict:
    return await _generate(session, settings, limit=limit)
