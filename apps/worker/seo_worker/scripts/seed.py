"""Seed a crafted demo dataset that exercises every flagging scenario.

Run with ``make seed`` (or ``python -m seo_worker.scripts.seed``). Pages:

* ai-video-editor   — high-value traffic decliner + a slipping key query (YoY confirms)
* video-marketing   — steady traffic but a key query loses rank (ranking decay only)
* getting-started   — 210 days since update, steady traffic (cadence_180 only)
* holiday-tips      — current dip that also occurred last year (seasonality demo)
* obscure-topic     — low traffic, declining (suppressed by the noise floor)
* new-feature       — fresh + growing (no flag)

This is the regression backbone: run ``make run-flagging`` and ``make gen-suggestions``
after seeding to see the full pipeline.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import text

from seo_core.config import get_settings
from seo_core.db.base import get_engine, get_sessionmaker
from seo_core.db.models import MetricDaily, Page, QueryMetricDaily
from seo_core.db.schema import create_all
from seo_core.enums import PageType, Source
from seo_core.flagging import windows as W

TODAY = date.today()
T = get_settings().thresholds
CUR, PRIOR = W.trailing_windows(TODAY, T.window_days, T.finalization_lag_days)
YOY_CUR = W.yoy_window(CUR)
HISTORY_START = TODAY - timedelta(days=420)  # > 13 months → YoY available
HISTORY_END = TODAY - timedelta(days=1)

_DATA_TABLES = [
    "review_events", "suggestions", "flags", "query_metric_daily",
    "metric_daily", "page_url_aliases", "job_runs", "pages",
]


def _days():
    d = HISTORY_START
    while d <= HISTORY_END:
        yield d
        d += timedelta(days=1)


def _page(url, page_type, *, updated_days, published_days=400, title=None) -> Page:
    slug = url.rsplit("/", 1)[-1]
    return Page(
        canonical_url=f"https://opus.pro{url}",
        path=url,
        page_type=page_type.value,
        title=title or url,
        meta_description=f"Current meta description for {url}.",
        h1=title or url,
        word_count=900,
        published_at=datetime.now(UTC) - timedelta(days=published_days),
        last_updated_at=datetime.now(UTC) - timedelta(days=updated_days),
        # Demo Webflow linkage so the "apply to Webflow" flow is exercisable.
        webflow_collection_id="demo_collection",
        webflow_item_id=f"demo_{slug}",
    )


def _clicks(page_id, fn) -> list[MetricDaily]:
    rows = []
    for d in _days():
        rows.append(
            MetricDaily(page_id=page_id, source=Source.GSC.value, metric_date=d, clicks=fn(d))
        )
        rows.append(
            MetricDaily(
                page_id=page_id, source=Source.GA4.value, metric_date=d, sessions=fn(d) * 1.4
            )
        )
    return rows


def _query(page_id, query, prior_pos, cur_pos, impr=40.0) -> list[QueryMetricDaily]:
    rows = []
    for d in _days():
        pos = cur_pos if CUR.contains(d) else prior_pos
        rows.append(
            QueryMetricDaily(
                page_id=page_id, query=query, metric_date=d, impressions=impr, avg_position=pos
            )
        )
    return rows


async def seed() -> None:
    engine = get_engine()
    await create_all(engine)
    maker = get_sessionmaker()
    async with maker() as session:
        await session.execute(
            text("TRUNCATE " + ", ".join(_DATA_TABLES) + " RESTART IDENTITY CASCADE")
        )

        decliner = _page("/blog/ai-video-editor", PageType.CMS_BLOG, updated_days=120,
                         title="AI Video Editor")
        ranking = _page("/blog/video-marketing", PageType.CMS_BLOG, updated_days=40,
                        title="Video Marketing Tips")
        stale = _page("/guides/getting-started", PageType.CMS_RESOURCE, updated_days=210,
                      title="Getting Started")
        seasonal = _page("/blog/holiday-tips", PageType.CMS_BLOG, updated_days=70,
                         title="Holiday Video Tips")
        low = _page("/blog/obscure-topic", PageType.CMS_BLOG, updated_days=50,
                    title="Obscure Topic")
        fresh = _page("/blog/new-feature", PageType.CMS_BLOG, updated_days=10, published_days=10,
                      title="New Feature")
        pages = [decliner, ranking, stale, seasonal, low, fresh]
        session.add_all(pages)
        await session.flush()

        rows: list = []
        # High-value decliner: 20/day baseline, collapses to 7/day in the current window.
        rows += _clicks(decliner.id, lambda d: 7.0 if CUR.contains(d) else 20.0)
        rows += _query(decliner.id, "ai video editor", prior_pos=6.0, cur_pos=14.0, impr=45)
        # Steady traffic, but a key query slips 4 -> 12.
        rows += _clicks(ranking.id, lambda d: 14.0)
        rows += _query(ranking.id, "video marketing tips", prior_pos=4.0, cur_pos=12.0, impr=60)
        # Stale but healthy.
        rows += _clicks(stale.id, lambda d: 16.0)
        # Seasonal: dips now AND dipped same period last year (YoY ~ flat).
        rows += _clicks(
            seasonal.id,
            lambda d: 7.0 if (CUR.contains(d) or YOY_CUR.contains(d)) else 20.0,
        )
        # Low traffic: ~1/day -> ~0.3/day (below the noise floor).
        rows += _clicks(low.id, lambda d: 0.3 if CUR.contains(d) else 1.0)
        # Fresh & growing.
        rows += _clicks(fresh.id, lambda d: 25.0 if CUR.contains(d) else 12.0)

        session.add_all(rows)
        await session.commit()

    print(f"Seeded 6 pages and {len(rows)} metric rows (history {HISTORY_START} … {HISTORY_END}).")
    print("Next: `make run-flagging` then `make gen-suggestions`.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
