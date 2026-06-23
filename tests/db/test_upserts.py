"""Upsert contract: URL→page resolution, the unmatched-URL safety valve, and idempotency."""

from __future__ import annotations

import os
from datetime import date

import pytest
from sqlalchemy import func, select

from seo_core.config import get_settings
from seo_core.db.models import MetricDaily, Page, PageUrlAlias
from seo_core.enums import PageType, Source
from seo_core.ingestion.records import MetricRecord, PageRecord
from seo_core.ingestion.upserts import upsert_metrics, upsert_pages

pytestmark = pytest.mark.skipif(
    os.getenv("DB_TESTS") != "1", reason="needs a running Postgres and DB_TESTS=1"
)

S = get_settings()
D = date(2026, 6, 1)


async def test_pages_and_metrics_join_across_url_variants(session):
    await upsert_pages(
        session,
        [PageRecord(raw_url="https://opus.pro/blog/foo", page_type=PageType.CMS_BLOG)],
        S,
    )
    await session.flush()

    # GSC reports the URL with www + a utm param; GA4 reports the bare path.
    await upsert_metrics(
        session,
        [
            MetricRecord(Source.GSC, "https://www.opus.pro/blog/foo?utm_source=x", D, clicks=10),
            MetricRecord(Source.GA4, "/blog/foo", D, sessions=20),
        ],
        S,
    )
    await session.commit()

    page = (await session.execute(select(Page))).scalar_one()
    rows = (
        await session.execute(select(MetricDaily).where(MetricDaily.page_id == page.id))
    ).scalars().all()
    by_source = {r.source: r for r in rows}
    assert by_source[Source.GSC.value].clicks == 10  # www + utm variant joined
    assert by_source[Source.GA4.value].sessions == 20  # bare path joined


async def test_unmatched_url_is_parked_not_dropped(session):
    await upsert_pages(session, [PageRecord(raw_url="https://opus.pro/known")], S)
    await session.flush()
    result = await upsert_metrics(
        session,
        [MetricRecord(Source.GSC, "https://opus.pro/does-not-exist", D, clicks=5)],
        S,
    )
    await session.commit()

    assert result["unmatched"] == 1
    assert (await session.execute(select(func.count()).select_from(MetricDaily))).scalar_one() == 0
    alias = (
        await session.execute(
            select(PageUrlAlias).where(PageUrlAlias.raw_url.like("%does-not-exist%"))
        )
    ).scalar_one()
    assert alias.page_id is None  # visible in the admin "unmatched" view, not lost


async def test_metric_upsert_is_idempotent(session):
    await upsert_pages(session, [PageRecord(raw_url="https://opus.pro/x")], S)
    await session.flush()
    rec = MetricRecord(Source.GSC, "https://opus.pro/x", D, clicks=10)
    await upsert_metrics(session, [rec], S)
    rec.clicks = 12  # re-pull with corrected value
    await upsert_metrics(session, [rec], S)
    await session.commit()

    rows = (await session.execute(select(MetricDaily))).scalars().all()
    assert len(rows) == 1  # one row, not two
    assert rows[0].clicks == 12  # overwritten
