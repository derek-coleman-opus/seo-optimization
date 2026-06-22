"""Review queue + per-page detail endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core import review

from ..deps import current_user, get_session
from ..schemas import PageDetailOut, QueueItem

router = APIRouter(tags=["queue"])


@router.get("/flags", response_model=list[QueueItem])
async def list_flags(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_user),
    status: list[str] | None = Query(default=None),
    flag_type: str | None = None,
    page_type: str | None = None,
    min_score: float | None = None,
    sort: str = "score",
    limit: int = Query(default=50, le=200),
    offset: int = 0,
):
    return await review.list_flags(
        session,
        statuses=status,
        flag_type=flag_type,
        page_type=page_type,
        min_score=min_score,
        sort=sort,
        limit=limit,
        offset=offset,
    )


@router.get("/pages/{page_id}", response_model=PageDetailOut)
async def get_page(
    page_id: int,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_user),
):
    detail = await review.page_detail(session, page_id)
    if detail is None:
        raise HTTPException(404, "Page not found")
    return detail
