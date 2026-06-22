"""End-to-end flagging against a real Postgres: detection, scoring, idempotency,
and auto-resolution on recovery."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from seo_core.config import get_settings
from seo_core.db.models import Flag, MetricDaily, Page, QueryMetricDaily
from seo_core.enums import FlagStatus, FlagType, Source
from seo_core.flagging import windows as W
from seo_core.flagging.service import run_flagging

pytestmark = pytest.mark.skipif(
    os.getenv("DB_TESTS") != "1", reason="needs a running Postgres and DB_TESTS=1"
)

AS_OF = date(2026, 6, 22)
T = get_settings().thresholds
CUR, PRIOR = W.trailing_windows(AS_OF, T.window_days, T.finalization_lag_days)


async def _add_page(session, url, *, last_updated_days=10) -> Page:
    p = Page(
        canonical_url=url,
        path=url.replace("https://opus.pro", ""),
        page_type="cms_blog",
        published_at=datetime.now(UTC) - timedelta(days=400),
        last_updated_at=datetime.now(UTC) - timedelta(days=last_updated_days),
        is_active=True,
    )
    session.add(p)
    await session.flush()
    return p


def _fill_clicks(page_id, window, value):
    d, rows = window.start, []
    while d <= window.end:
        rows.append(
            MetricDaily(page_id=page_id, source=Source.GSC.value, metric_date=d, clicks=value)
        )
        d += timedelta(days=1)
    return rows


async def _seed_query(session, page_id, query, prior_pos, cur_pos, impr=10.0):
    for window, pos in ((PRIOR, prior_pos), (CUR, cur_pos)):
        d = window.start
        while d <= window.end:
            session.add(
                QueryMetricDaily(
                    page_id=page_id, query=query, metric_date=d, impressions=impr, avg_position=pos
                )
            )
            d += timedelta(days=1)


async def test_flagging_detects_scores_and_is_idempotent(session):
    # A clear high-value decliner: 560 -> 210 clicks, key query slipped 6 -> 14.
    decliner = await _add_page(session, "https://opus.pro/blog/decliner")
    for r in _fill_clicks(decliner.id, PRIOR, 20.0) + _fill_clicks(decliner.id, CUR, 7.5):
        session.add(r)
    await _seed_query(session, decliner.id, "ai video editor", prior_pos=6.0, cur_pos=14.0, impr=12)

    # A stale-but-healthy page: 180+ days old, steady traffic.
    stale = await _add_page(session, "https://opus.pro/blog/stale", last_updated_days=200)
    for r in _fill_clicks(stale.id, PRIOR, 10.0) + _fill_clicks(stale.id, CUR, 10.0):
        session.add(r)

    # A healthy fresh page: recent, steady traffic → no flags.
    healthy = await _add_page(session, "https://opus.pro/blog/healthy")
    for r in _fill_clicks(healthy.id, PRIOR, 30.0) + _fill_clicks(healthy.id, CUR, 31.0):
        session.add(r)

    await session.flush()

    summary = await run_flagging(session, AS_OF)
    await session.commit()
    assert summary["pages"] == 3

    flags = (await session.execute(select(Flag))).scalars().all()
    by_page: dict[int, set[str]] = {}
    score_by = {}
    for f in flags:
        by_page.setdefault(f.page_id, set()).add(f.flag_type)
        score_by[(f.page_id, f.flag_type)] = f.score

    assert FlagType.TRAFFIC_DECAY.value in by_page[decliner.id]
    assert FlagType.RANKING_DECAY.value in by_page[decliner.id]
    assert FlagType.CADENCE_180.value in by_page[stale.id]
    assert healthy.id not in by_page  # healthy page gets nothing

    # The high-value decliner outranks the stale-but-healthy page.
    assert score_by[(decliner.id, FlagType.TRAFFIC_DECAY.value)] > score_by[
        (stale.id, FlagType.CADENCE_180.value)
    ]

    # Idempotency: a second identical pass creates no new flags.
    before = (await session.execute(select(func.count()).select_from(Flag))).scalar_one()
    await run_flagging(session, AS_OF)
    await session.commit()
    after = (await session.execute(select(func.count()).select_from(Flag))).scalar_one()
    assert before == after


async def test_recovery_auto_resolves_flag(session):
    page = await _add_page(session, "https://opus.pro/blog/recovers")
    for r in _fill_clicks(page.id, PRIOR, 20.0) + _fill_clicks(page.id, CUR, 7.0):
        session.add(r)
    await session.flush()

    await run_flagging(session, AS_OF)
    await session.commit()
    open_flag = (
        await session.execute(
            select(Flag).where(
                Flag.page_id == page.id, Flag.flag_type == FlagType.TRAFFIC_DECAY.value
            )
        )
    ).scalar_one()
    assert open_flag.status == FlagStatus.OPEN.value

    # Traffic recovers: bump the current window back up, re-run.
    recovered = await session.execute(
        select(MetricDaily).where(
            MetricDaily.page_id == page.id, MetricDaily.metric_date >= CUR.start
        )
    )
    for r in recovered.scalars():
        r.clicks = 21.0
    await session.flush()

    await run_flagging(session, AS_OF)
    await session.commit()
    await session.refresh(open_flag)
    assert open_flag.status == FlagStatus.AUTO_RESOLVED.value
