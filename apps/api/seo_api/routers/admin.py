"""Admin endpoints: trigger jobs on demand, list recent job runs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core import pipeline
from seo_core.db.models import JobRun

from ..deps import get_session, require_admin

router = APIRouter(prefix="/jobs", tags=["admin"])

_JOBS = {
    "ingest-inventory": pipeline.ingest_inventory,
    "ingest-metrics": pipeline.ingest_metrics,
    "ingest-rankings": pipeline.ingest_rankings,
    "ingest-all": pipeline.ingest_all,
    "run-flagging": pipeline.run_flagging,
    "generate-suggestions": pipeline.generate_suggestions,
}


@router.post("/{name}/run")
async def run_job(
    name: str,
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_admin),
):
    job = _JOBS.get(name)
    if job is None:
        raise HTTPException(404, f"Unknown job '{name}'. Known: {sorted(_JOBS)}")
    return await job(session)


@router.get("")
async def list_job_runs(
    session: AsyncSession = Depends(get_session),
    _: str = Depends(require_admin),
    limit: int = 20,
):
    rows = (
        await session.execute(select(JobRun).order_by(JobRun.started_at.desc()).limit(limit))
    ).scalars().all()
    return [
        {
            "id": r.id,
            "job_name": r.job_name,
            "status": r.status,
            "started_at": r.started_at,
            "finished_at": r.finished_at,
            "rows_written": r.rows_written,
            "error": r.error,
        }
        for r in rows
    ]
