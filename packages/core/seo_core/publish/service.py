"""Apply an approved suggestion to Webflow (staged) and record the push + audit event."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import Settings, get_settings
from seo_core.db.models import Page, ReviewEvent, Suggestion, WebflowPush
from seo_core.enums import ReviewAction, SuggestionStatus
from seo_core.publish.webflow import build_field_data, build_webflow_writer


class ApplyError(ValueError):
    """Validation error that should map to a 4xx (not a recorded push failure)."""


async def apply_to_webflow(
    session: AsyncSession,
    suggestion_id: int,
    *,
    user: str,
    settings: Settings | None = None,
    writer=None,
) -> WebflowPush:
    settings = settings or get_settings()
    writer = writer or build_webflow_writer(settings)

    sugg = await session.get(Suggestion, suggestion_id)
    if sugg is None:
        raise ApplyError("Suggestion not found")
    if sugg.status not in (SuggestionStatus.APPROVED.value, SuggestionStatus.EDITED.value):
        raise ApplyError("Only approved or edited suggestions can be pushed to Webflow")

    page = await session.get(Page, sugg.page_id)
    if page is None or not page.webflow_collection_id or not page.webflow_item_id:
        raise ApplyError("Page is not linked to a Webflow CMS item")

    title = sugg.edited_title or sugg.suggested_title
    meta = sugg.edited_meta or sugg.suggested_meta

    try:
        current = await writer.get_item(page.webflow_collection_id, page.webflow_item_id)
        field_data = build_field_data(
            settings.webflow_field_map,
            title=title,
            meta=meta,
            aeo=sugg.aeo,
            current_field_data=current,
        )
        response = await writer.update_item(
            page.webflow_collection_id, page.webflow_item_id, field_data
        )
        push = WebflowPush(
            suggestion_id=sugg.id,
            page_id=page.id,
            status="staged",
            published=False,
            fields=field_data,
            response=response,
            pushed_by=user,
        )
    except Exception as exc:  # noqa: BLE001 — record the failure, surface via status
        push = WebflowPush(
            suggestion_id=sugg.id,
            page_id=page.id,
            status="failed",
            fields=None,
            response={"error": str(exc)},
            pushed_by=user,
        )

    session.add(push)
    await session.flush()
    session.add(
        ReviewEvent(
            entity_type="suggestion",
            entity_id=sugg.id,
            page_id=page.id,
            user_email=user,
            action=ReviewAction.APPLIED.value,
            detail={"webflow_push_id": push.id, "status": push.status},
        )
    )
    return push
