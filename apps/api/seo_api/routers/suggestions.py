"""Suggestion actions: approve / edit / dismiss, and per-page regenerate."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core import review
from seo_core.enums import FlagStatus, SuggestionStatus
from seo_core.publish.service import ApplyError, apply_to_webflow
from seo_core.suggestions.generate import generate_for_open_flags

from ..deps import current_user, get_session
from ..schemas import EditBody, SuggestionOut, WebflowPushOut

router = APIRouter(prefix="/suggestions", tags=["suggestions"])


@router.post("/{suggestion_id}/approve", response_model=SuggestionOut)
async def approve(
    suggestion_id: int,
    session: AsyncSession = Depends(get_session),
    user: str = Depends(current_user),
):
    sugg = await review.update_suggestion(
        session, suggestion_id, user=user, new_status=SuggestionStatus.APPROVED
    )
    if sugg is None:
        raise HTTPException(404, "Suggestion not found")
    # Approving a suggestion marks its driving flag as actioned.
    if sugg.flag_id:
        await review.set_flag_status(
            session, sugg.flag_id, user=user, new_status=FlagStatus.ACTIONED
        )
    return sugg


@router.post("/{suggestion_id}/edit", response_model=SuggestionOut)
async def edit(
    suggestion_id: int,
    body: EditBody,
    session: AsyncSession = Depends(get_session),
    user: str = Depends(current_user),
):
    sugg = await review.update_suggestion(
        session,
        suggestion_id,
        user=user,
        new_status=SuggestionStatus.EDITED,
        edits=body.model_dump(exclude_none=True),
    )
    if sugg is None:
        raise HTTPException(404, "Suggestion not found")
    return sugg


@router.post("/{suggestion_id}/dismiss", response_model=SuggestionOut)
async def dismiss(
    suggestion_id: int,
    session: AsyncSession = Depends(get_session),
    user: str = Depends(current_user),
):
    sugg = await review.update_suggestion(
        session, suggestion_id, user=user, new_status=SuggestionStatus.DISMISSED
    )
    if sugg is None:
        raise HTTPException(404, "Suggestion not found")
    return sugg


@router.post("/{suggestion_id}/apply", response_model=WebflowPushOut)
async def apply(
    suggestion_id: int,
    session: AsyncSession = Depends(get_session),
    user: str = Depends(current_user),
):
    """Stage the approved suggestion to Webflow (does not publish)."""
    try:
        return await apply_to_webflow(session, suggestion_id, user=user)
    except ApplyError as exc:
        raise HTTPException(400, str(exc)) from exc


router_pages = APIRouter(prefix="/pages", tags=["suggestions"])


@router_pages.post("/{page_id}/regenerate")
async def regenerate(
    page_id: int,
    session: AsyncSession = Depends(get_session),
    user: str = Depends(current_user),
):
    """Force-generate a fresh suggestion version for the page's top open flag."""
    return await generate_for_open_flags(session, limit=1, page_id=page_id, force=True)
