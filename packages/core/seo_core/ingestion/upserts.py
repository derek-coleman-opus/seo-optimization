"""The only writer to the inventory and metric tables.

Centralizes two things the rest of the system depends on:

* **URL → page resolution.** Every raw URL is normalized and recorded as an alias;
  a normalized form that matches no page leaves ``page_id`` NULL (the "unmatched
  URLs" safety valve) and the metric is skipped rather than silently mis-joined.
* **Idempotency.** All writes are ``INSERT ... ON CONFLICT DO UPDATE`` keyed on the
  natural keys, so re-pulling a day (e.g. the 3-day late-data tail) overwrites
  instead of duplicating.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import Settings
from seo_core.db.models import MetricDaily, Page, PageUrlAlias, QueryMetricDaily
from seo_core.enums import Source
from seo_core.ingestion.records import MetricRecord, PageRecord, QueryMetricRecord
from seo_core.urls import NormalizedUrl, normalize_url

_METRIC_COLS = (
    "clicks",
    "impressions",
    "ctr",
    "avg_position",
    "sessions",
    "engaged_sessions",
    "conversions",
    "est_traffic",
    "ranked_keywords",
    "avg_kw_position",
)
_QUERY_COLS = ("clicks", "impressions", "ctr", "avg_position")


def _norm(raw: str, s: Settings) -> NormalizedUrl:
    return normalize_url(
        raw, site_origin=s.seo_site_origin, parked_hosts=frozenset(s.parked_hosts)
    )


async def _canonical_to_page_id(session: AsyncSession) -> dict[str, int]:
    rows = (await session.execute(select(Page.canonical_url, Page.id))).all()
    return dict(rows)


async def _upsert_alias(
    session: AsyncSession, source: str, raw_url: str, normalized: str, page_id: int | None
) -> None:
    stmt = pg_insert(PageUrlAlias).values(
        source=source,
        raw_url=raw_url,
        normalized=normalized,
        page_id=page_id,
        first_seen_at=func.now(),
        last_seen_at=func.now(),
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["source", "raw_url"],
            set_={"normalized": normalized, "page_id": page_id, "last_seen_at": func.now()},
        )
    )


async def upsert_pages(session: AsyncSession, records: list[PageRecord], s: Settings) -> dict:
    """Upsert the canonical inventory and bind Webflow aliases."""
    for r in records:
        norm = _norm(r.raw_url, s)
        stmt = pg_insert(Page).values(
            canonical_url=norm.canonical_url,
            path=norm.path,
            page_type=r.page_type.value,
            title=r.title,
            published_at=r.published_at,
            last_updated_at=r.last_updated_at,
            webflow_collection_id=r.webflow_collection_id,
            webflow_item_id=r.webflow_item_id,
            is_active=True,
        )
        update = {
            c: getattr(stmt.excluded, c)
            for c in (
                "path",
                "page_type",
                "title",
                "published_at",
                "last_updated_at",
                "webflow_collection_id",
                "webflow_item_id",
                "is_active",
            )
        }
        update["updated_at"] = func.now()
        await session.execute(
            stmt.on_conflict_do_update(index_elements=["canonical_url"], set_=update)
        )
    await session.flush()

    page_ids = await _canonical_to_page_id(session)
    for r in records:
        norm = _norm(r.raw_url, s)
        await _upsert_alias(
            session, Source.WEBFLOW.value, r.raw_url, norm.canonical_url,
            page_ids.get(norm.canonical_url),
        )
    return {"pages": len(records)}


async def upsert_metrics(session: AsyncSession, records: list[MetricRecord], s: Settings) -> dict:
    page_ids = await _canonical_to_page_id(session)
    written = unmatched = 0
    for r in records:
        norm = _norm(r.raw_url, s)
        page_id = page_ids.get(norm.canonical_url)
        await _upsert_alias(session, r.source.value, r.raw_url, norm.canonical_url, page_id)
        if page_id is None:
            unmatched += 1
            continue
        cols = {c: getattr(r, c) for c in _METRIC_COLS if getattr(r, c) is not None}
        if not cols:
            continue
        stmt = pg_insert(MetricDaily).values(
            page_id=page_id,
            source=r.source.value,
            metric_date=r.metric_date,
            ingested_at=func.now(),
            **cols,
        )
        set_ = {k: getattr(stmt.excluded, k) for k in cols}
        set_["ingested_at"] = func.now()
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=["page_id", "source", "metric_date"], set_=set_
            )
        )
        written += 1
    return {"written": written, "unmatched": unmatched}


async def upsert_query_metrics(
    session: AsyncSession, records: list[QueryMetricRecord], s: Settings
) -> dict:
    page_ids = await _canonical_to_page_id(session)
    written = unmatched = 0
    for r in records:
        norm = _norm(r.raw_url, s)
        page_id = page_ids.get(norm.canonical_url)
        await _upsert_alias(session, Source.GSC.value, r.raw_url, norm.canonical_url, page_id)
        if page_id is None:
            unmatched += 1
            continue
        cols = {c: getattr(r, c) for c in _QUERY_COLS if getattr(r, c) is not None}
        stmt = pg_insert(QueryMetricDaily).values(
            page_id=page_id,
            query=r.query,
            metric_date=r.metric_date,
            ingested_at=func.now(),
            **cols,
        )
        set_ = {k: getattr(stmt.excluded, k) for k in cols}
        set_["ingested_at"] = func.now()
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=["page_id", "query", "metric_date"], set_=set_
            )
        )
        written += 1
    return {"written": written, "unmatched": unmatched}
