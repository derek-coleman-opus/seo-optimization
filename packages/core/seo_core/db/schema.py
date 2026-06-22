"""Schema creation helpers, including partition management for the time-series tables.

The two metric tables are declared ``PARTITION BY RANGE (metric_date)`` on their
models. A partitioned parent can't hold rows until a partition exists, so after
``create_all`` we attach a ``DEFAULT`` partition (catch-all) to each. Monthly
partitions are an optimization a maintenance job can add via :func:`month_partition_ddl`.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

import seo_core.db.models  # noqa: F401  (register all tables on Base.metadata)
from seo_core.db.base import Base

_PARTITIONED = ["metric_daily", "query_metric_daily"]

DEFAULT_PARTITION_DDL = [
    f"CREATE TABLE IF NOT EXISTS {t}_default PARTITION OF {t} DEFAULT" for t in _PARTITIONED
]


def month_partition_ddl(table: str, year: int, month: int) -> str:
    """DDL for a single month partition, e.g. metric_daily_2026_06 (half-open range)."""
    start = date(year, month, 1)
    nxt = date(year + (month == 12), (month % 12) + 1, 1)
    name = f"{table}_{year:04d}_{month:02d}"
    return (
        f"CREATE TABLE IF NOT EXISTS {name} PARTITION OF {table} "
        f"FOR VALUES FROM ('{start.isoformat()}') TO ('{nxt.isoformat()}')"
    )


async def create_all(engine: AsyncEngine) -> None:
    """Create every table (partitioned where declared) + the default partitions."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for stmt in DEFAULT_PARTITION_DDL:
            await conn.execute(text(stmt))


async def drop_all(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
