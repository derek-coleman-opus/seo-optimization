"""On-demand, cost-aware optimization for SELECTED pages (batch or individual)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.suggestions.generate import estimate_optimization, optimize_pages

from ..deps import current_user, get_session
from ..schemas import OptimizeBody

router = APIRouter(prefix="/optimize", tags=["optimize"])


@router.post("/estimate")
async def estimate(
    body: OptimizeBody,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_user),
):
    """Return the estimated cost (DataForSEO calls + LLM) before spending anything."""
    return await estimate_optimization(session, body.page_ids)


@router.post("/run")
async def run(
    body: OptimizeBody,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(current_user),
):
    """Research competitors + generate AEO suggestions for the selected pages only."""
    return await optimize_pages(session, body.page_ids)
