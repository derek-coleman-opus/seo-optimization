"""APScheduler registration for the recurring pipeline jobs.

Cadences mirror the design: inventory + metrics daily, rankings twice weekly,
flagging weekly, suggestions weekly (after flagging). Each run is wrapped so a
:class:`JobRun` row records start/finish/status for observability. Jobs call the
core services, so moving to Celery/Cloud Scheduler later won't touch domain logic.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.db.base import get_sessionmaker
from seo_core.db.models import JobRun
from seo_worker import jobs

log = logging.getLogger("seo_worker.scheduler")


async def run_job(name: str, work: Callable[[AsyncSession], Awaitable[dict]]) -> dict:
    """Execute a job in its own session, recording a JobRun (success or failure)."""
    maker = get_sessionmaker()
    async with maker() as session:
        record = JobRun(job_name=name, status="running")
        session.add(record)
        await session.flush()
        try:
            result = await work(session)
            record.status = "success"
            record.finished_at = datetime.now(UTC)
            record.rows_written = int(sum(v for v in _ints(result)))
            await session.commit()
            log.info("job %s ok: %s", name, result)
            return result
        except Exception as exc:  # noqa: BLE001 — record then re-raise
            await session.rollback()
            async with maker() as s2:  # separate tx so the failure is persisted
                s2.add(
                    JobRun(
                        job_name=name,
                        status="failed",
                        finished_at=datetime.now(UTC),
                        error=str(exc),
                    )
                )
                await s2.commit()
            log.exception("job %s failed", name)
            raise


def _ints(result: dict) -> list[int]:
    out = []
    for v in result.values():
        if isinstance(v, int):
            out.append(v)
        elif isinstance(v, dict):
            out += _ints(v)
    return out


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        lambda: run_job("ingest_inventory", jobs.ingest_inventory),
        CronTrigger(hour=2, minute=0),
        id="ingest_inventory",
    )
    scheduler.add_job(
        lambda: run_job("ingest_metrics", jobs.ingest_metrics),
        CronTrigger(hour=3, minute=0),
        id="ingest_metrics",
    )
    scheduler.add_job(
        lambda: run_job("ingest_rankings", jobs.ingest_rankings),
        CronTrigger(day_of_week="mon,thu", hour=4, minute=0),
        id="ingest_rankings",
    )
    scheduler.add_job(
        lambda: run_job("run_flagging", jobs.run_flagging),
        CronTrigger(day_of_week="mon", hour=6, minute=0),
        id="run_flagging",
    )
    # NOTE: the expensive optimization step (DataForSEO research + Claude AEO generation)
    # is deliberately NOT scheduled. It runs only on-demand for pages the team selects,
    # behind a cost estimate — so we never spend API budget across the whole site.
    return scheduler


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    scheduler = build_scheduler()
    scheduler.start()
    log.info("scheduler started; jobs: %s", [j.id for j in scheduler.get_jobs()])
    loop = asyncio.get_event_loop()
    try:
        loop.run_forever()
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()


if __name__ == "__main__":
    main()
