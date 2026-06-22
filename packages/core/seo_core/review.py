"""Review-queue read/write logic (human-in-the-loop actions).

Lives in core (not the router) so the state transitions and the append-only audit
trail are testable without HTTP. Every mutation records a :class:`ReviewEvent` with the
acting user's email.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.db.models import Flag, MetricDaily, Page, ReviewEvent, Suggestion, WebflowPush
from seo_core.enums import (
    ACTIVE_FLAG_STATUSES,
    FlagStatus,
    ReviewAction,
    Source,
    SuggestionStatus,
)

SPARKLINE_DAYS = 90


async def _record(
    session: AsyncSession,
    *,
    entity_type: str,
    entity_id: int,
    page_id: int | None,
    user: str,
    action: ReviewAction,
    from_status: str | None = None,
    to_status: str | None = None,
    detail: dict | None = None,
) -> None:
    session.add(
        ReviewEvent(
            entity_type=entity_type,
            entity_id=entity_id,
            page_id=page_id,
            user_email=user,
            action=action.value,
            from_status=from_status,
            to_status=to_status,
            detail=detail,
        )
    )


async def list_flags(
    session: AsyncSession,
    *,
    statuses: list[str] | None = None,
    flag_type: str | None = None,
    page_type: str | None = None,
    min_score: float | None = None,
    sort: str = "score",
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """The review queue: flags + page summary + latest suggestion status."""
    statuses = statuses or [s.value for s in ACTIVE_FLAG_STATUSES]
    q = select(Flag, Page).join(Page, Page.id == Flag.page_id).where(Flag.status.in_(statuses))
    if flag_type:
        q = q.where(Flag.flag_type == flag_type)
    if page_type:
        q = q.where(Page.page_type == page_type)
    if min_score is not None:
        q = q.where(Flag.score >= min_score)
    order = Flag.detected_at.desc() if sort == "recent" else Flag.score.desc()
    q = q.order_by(order).limit(limit).offset(offset)
    rows = (await session.execute(q)).all()

    page_ids = [page.id for _, page in rows]
    latest: dict[int, str] = {}
    if page_ids:
        for page_id, status, _ in (
            await session.execute(
                select(Suggestion.page_id, Suggestion.status, Suggestion.version)
                .where(Suggestion.page_id.in_(page_ids))
                .order_by(Suggestion.page_id, Suggestion.version.desc())
            )
        ).all():
            latest.setdefault(page_id, status)

    return [
        {
            "id": flag.id,
            "page_id": page.id,
            "path": page.path,
            "title": page.title,
            "page_type": page.page_type,
            "flag_type": flag.flag_type,
            "severity": flag.severity,
            "score": round(flag.score, 1),
            "status": flag.status,
            "detected_at": flag.detected_at,
            "evidence": flag.evidence,
            "latest_suggestion_status": latest.get(page.id),
        }
        for flag, page in rows
    ]


async def page_detail(session: AsyncSession, page_id: int) -> dict | None:
    page = await session.get(Page, page_id)
    if page is None:
        return None

    since = datetime.now(UTC).date() - timedelta(days=SPARKLINE_DAYS)
    metric_rows = (
        await session.execute(
            select(MetricDaily)
            .where(MetricDaily.page_id == page_id, MetricDaily.metric_date >= since)
            .order_by(MetricDaily.metric_date)
        )
    ).scalars().all()
    series: dict[str, list[dict]] = {"gsc_clicks": [], "ga4_sessions": []}
    for m in metric_rows:
        if m.source == Source.GSC.value and m.clicks is not None:
            series["gsc_clicks"].append({"date": m.metric_date.isoformat(), "value": m.clicks})
        elif m.source == Source.GA4.value and m.sessions is not None:
            series["ga4_sessions"].append({"date": m.metric_date.isoformat(), "value": m.sessions})

    flags = (
        await session.execute(
            select(Flag).where(Flag.page_id == page_id).order_by(Flag.score.desc())
        )
    ).scalars().all()
    suggestions = (
        await session.execute(
            select(Suggestion)
            .where(Suggestion.page_id == page_id)
            .order_by(Suggestion.version.desc())
        )
    ).scalars().all()
    events = (
        await session.execute(
            select(ReviewEvent)
            .where(ReviewEvent.page_id == page_id)
            .order_by(ReviewEvent.created_at.desc())
        )
    ).scalars().all()
    webflow_pushes = (
        await session.execute(
            select(WebflowPush)
            .where(WebflowPush.page_id == page_id)
            .order_by(WebflowPush.created_at.desc())
        )
    ).scalars().all()

    return {"page": page, "metrics": series, "flags": flags, "suggestions": suggestions,
            "events": events, "webflow_pushes": webflow_pushes}


async def set_flag_status(
    session: AsyncSession,
    flag_id: int,
    *,
    user: str,
    new_status: FlagStatus,
    reason: str | None = None,
    snooze_until: date | None = None,
) -> Flag | None:
    flag = await session.get(Flag, flag_id)
    if flag is None:
        return None
    prev = flag.status
    flag.status = new_status.value
    if reason is not None:
        flag.dismissed_reason = reason
    if snooze_until is not None:
        flag.snooze_until = snooze_until
    action = ReviewAction.SNOOZED if new_status is FlagStatus.SNOOZED else (
        ReviewAction.DISMISSED if new_status is FlagStatus.DISMISSED else ReviewAction.STATUS_CHANGE
    )
    await _record(
        session,
        entity_type="flag",
        entity_id=flag.id,
        page_id=flag.page_id,
        user=user,
        action=action,
        from_status=prev,
        to_status=new_status.value,
        detail={"reason": reason} if reason else None,
    )
    return flag


async def update_suggestion(
    session: AsyncSession,
    suggestion_id: int,
    *,
    user: str,
    new_status: SuggestionStatus,
    edits: dict | None = None,
) -> Suggestion | None:
    sugg = await session.get(Suggestion, suggestion_id)
    if sugg is None:
        return None
    prev = sugg.status
    sugg.status = new_status.value
    action = ReviewAction.STATUS_CHANGE
    if edits:
        sugg.edited_title = edits.get("title", sugg.edited_title)
        sugg.edited_meta = edits.get("meta", sugg.edited_meta)
        if "payload" in edits:
            sugg.edited_payload = edits["payload"]
        action = ReviewAction.EDITED
    await _record(
        session,
        entity_type="suggestion",
        entity_id=sugg.id,
        page_id=sugg.page_id,
        user=user,
        action=action,
        from_status=prev,
        to_status=new_status.value,
        detail=edits or None,
    )
    return sugg
