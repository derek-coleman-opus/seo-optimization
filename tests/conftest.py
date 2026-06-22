"""Shared test fixtures.

DB-backed tests are gated on ``DB_TESTS=1`` (set by ``make test-db``) and a running
Postgres, so the offline ``make test`` suite never touches a database.
"""

from __future__ import annotations

import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from seo_core.config import get_settings
from seo_core.db import schema

requires_db = pytest.mark.skipif(
    os.getenv("DB_TESTS") != "1", reason="needs a running Postgres and DB_TESTS=1"
)

_TABLES = [
    "review_events",
    "suggestions",
    "flags",
    "query_metric_daily",
    "metric_daily",
    "page_url_aliases",
    "job_runs",
    "pages",
]


@pytest_asyncio.fixture
async def session() -> AsyncSession:
    engine = create_async_engine(get_settings().database_url)
    await schema.create_all(engine)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE " + ", ".join(_TABLES) + " RESTART IDENTITY CASCADE"))
    maker = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with maker() as s:
        yield s
    await engine.dispose()
