"""Gather competitor research for a page's target keywords, with DB-cached reuse.

Cost control: caps the number of keywords researched per page and reuses cached SERP
snapshots within ``research_cache_days`` instead of re-calling DataForSEO.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import Settings
from seo_core.db.models import ResearchSnapshot
from seo_core.research.analyze import analyze_keyword
from seo_core.research.ports import SerpResearchClient


async def gather_research(
    session: AsyncSession,
    page_id: int,
    keywords: list[str],
    settings: Settings,
    client: SerpResearchClient,
) -> list[dict]:
    """Return research payloads (one per keyword), capped and cached."""
    cutoff = datetime.now(UTC) - timedelta(days=settings.research_cache_days)
    fetch_competitors = client.name == "dataforseo"  # only fetch when SERP URLs are real
    out: list[dict] = []

    for keyword in keywords[: settings.optimize_max_queries_per_page]:
        snap = await session.scalar(
            select(ResearchSnapshot).where(
                ResearchSnapshot.page_id == page_id, ResearchSnapshot.keyword == keyword
            )
        )
        if snap is not None and snap.fetched_at >= cutoff:
            out.append(snap.payload)
            continue

        analysis = await analyze_keyword(
            client, keyword, settings, fetch_competitors=fetch_competitors
        )
        payload = analysis.to_payload()
        if snap is not None:
            snap.payload = payload
            snap.source = client.name
            snap.fetched_at = datetime.now(UTC)
        else:
            session.add(
                ResearchSnapshot(
                    page_id=page_id, keyword=keyword, source=client.name, payload=payload
                )
            )
        await session.flush()
        out.append(payload)

    return out
