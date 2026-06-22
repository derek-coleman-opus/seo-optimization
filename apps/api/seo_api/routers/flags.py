"""Flag actions: dismiss / snooze."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core import review
from seo_core.enums import FlagStatus

from ..deps import current_user, get_session
from ..schemas import DismissBody, FlagOut, SnoozeBody

router = APIRouter(prefix="/flags", tags=["flags"])


@router.post("/{flag_id}/dismiss", response_model=FlagOut)
async def dismiss_flag(
    flag_id: int,
    body: DismissBody,
    session: AsyncSession = Depends(get_session),
    user: str = Depends(current_user),
):
    flag = await review.set_flag_status(
        session, flag_id, user=user, new_status=FlagStatus.DISMISSED, reason=body.reason
    )
    if flag is None:
        raise HTTPException(404, "Flag not found")
    return flag


@router.post("/{flag_id}/snooze", response_model=FlagOut)
async def snooze_flag(
    flag_id: int,
    body: SnoozeBody,
    session: AsyncSession = Depends(get_session),
    user: str = Depends(current_user),
):
    flag = await review.set_flag_status(
        session, flag_id, user=user, new_status=FlagStatus.SNOOZED, snooze_until=body.until
    )
    if flag is None:
        raise HTTPException(404, "Flag not found")
    return flag


@router.post("/{flag_id}/review", response_model=FlagOut)
async def mark_in_review(
    flag_id: int,
    session: AsyncSession = Depends(get_session),
    user: str = Depends(current_user),
):
    flag = await review.set_flag_status(
        session, flag_id, user=user, new_status=FlagStatus.IN_REVIEW
    )
    if flag is None:
        raise HTTPException(404, "Flag not found")
    return flag
