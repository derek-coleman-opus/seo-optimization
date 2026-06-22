"""Assemble :class:`PageInput` objects from the database for a flagging pass.

Loads the metric history each rule needs (clicks for YoY → ~400 days; query series
for ranking → ~65 days) plus the most recent resolved cadence flag per page (for the
re-flag cooldown). For v1 this loads the working set into memory and groups in Python;
at much larger scale this would be chunked by page batches.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.db.models import Flag, MetricDaily, Page, QueryMetricDaily
from seo_core.enums import FlagStatus, FlagType, Source
from seo_core.flagging.types import PageInput, QuerySeries

YOY_LOOKBACK_DAYS = 400
QUERY_LOOKBACK_DAYS = 65
_CADENCE_TYPES = [
    FlagType.CADENCE_30.value,
    FlagType.CADENCE_60.value,
    FlagType.CADENCE_90.value,
    FlagType.CADENCE_180.value,
]
_RESOLVED = [FlagStatus.ACTIONED.value, FlagStatus.DISMISSED.value, FlagStatus.AUTO_RESOLVED.value]


async def load_page_inputs(session: AsyncSession, as_of: date) -> list[PageInput]:
    pages = (await session.execute(select(Page).where(Page.is_active.is_(True)))).scalars().all()
    inputs: dict[int, PageInput] = {
        p.id: PageInput(
            page_id=p.id,
            published_at=p.published_at.date() if p.published_at else None,
            last_updated_at=p.last_updated_at.date() if p.last_updated_at else None,
        )
        for p in pages
    }
    if not inputs:
        return []

    # Daily metrics (clicks/sessions/semrush) over the YoY lookback.
    since = as_of - timedelta(days=YOY_LOOKBACK_DAYS)
    history_start: dict[int, date] = {}
    metrics = (
        await session.execute(
            select(MetricDaily).where(
                MetricDaily.metric_date >= since, MetricDaily.metric_date <= as_of
            )
        )
    ).scalars()
    for m in metrics:
        pi = inputs.get(m.page_id)
        if pi is None:
            continue
        hs = history_start.get(m.page_id)
        if hs is None or m.metric_date < hs:
            history_start[m.page_id] = m.metric_date
        if m.source == Source.GSC.value and m.clicks is not None:
            pi.gsc_clicks[m.metric_date] = m.clicks
        elif m.source == Source.GA4.value and m.sessions is not None:
            pi.ga4_sessions[m.metric_date] = m.sessions
        elif m.source == Source.SEMRUSH.value:
            if m.avg_kw_position is not None:
                pi.semrush_position[m.metric_date] = m.avg_kw_position
            if m.ranked_keywords is not None:
                pi.semrush_keywords[m.metric_date] = m.ranked_keywords
    for pid, hs in history_start.items():
        inputs[pid].history_start = hs

    # GSC per-query series over the (shorter) ranking lookback.
    q_since = as_of - timedelta(days=QUERY_LOOKBACK_DAYS)
    per_page_queries: dict[int, dict[str, QuerySeries]] = defaultdict(dict)
    qrows = (
        await session.execute(
            select(QueryMetricDaily).where(
                QueryMetricDaily.metric_date >= q_since, QueryMetricDaily.metric_date <= as_of
            )
        )
    ).scalars()
    for r in qrows:
        if r.page_id not in inputs:
            continue
        bucket = per_page_queries[r.page_id]
        qs = bucket.get(r.query)
        if qs is None:
            qs = QuerySeries(query=r.query)
            bucket[r.query] = qs
        if r.impressions is not None:
            qs.impressions[r.metric_date] = r.impressions
        if r.avg_position is not None:
            qs.positions[r.metric_date] = r.avg_position
    for pid, bucket in per_page_queries.items():
        inputs[pid].queries = list(bucket.values())

    # Most recent resolved cadence flag per page (re-flag cooldown inputs).
    cad_rows = (
        await session.execute(
            select(Flag)
            .where(Flag.status.in_(_RESOLVED), Flag.flag_type.in_(_CADENCE_TYPES))
            .order_by(Flag.page_id, Flag.updated_at.desc())
        )
    ).scalars()
    seen: set[int] = set()
    for f in cad_rows:
        if f.page_id in seen or f.page_id not in inputs:
            continue
        seen.add(f.page_id)
        pi = inputs[f.page_id]
        ref = (f.evidence or {}).get("reference_date")
        if ref:
            pi.last_reviewed_reference = date.fromisoformat(ref)
        pi.last_cadence_resolved_on = f.updated_at.date() if f.updated_at else None

    return list(inputs.values())
