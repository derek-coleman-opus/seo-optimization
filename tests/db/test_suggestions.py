"""Suggestion generation against the DB using the deterministic mock engine."""

from __future__ import annotations

import os
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from seo_core.db.models import Flag, Page, ReviewEvent, Suggestion
from seo_core.enums import FlagStatus, FlagType, Severity, SuggestionStatus
from seo_core.suggestions.generate import MockSuggestionEngine, generate_for_open_flags

pytestmark = pytest.mark.skipif(
    os.getenv("DB_TESTS") != "1", reason="needs a running Postgres and DB_TESTS=1"
)


async def _page_with_open_flag(session, score=80.0) -> tuple[Page, Flag]:
    page = Page(
        canonical_url="https://opus.pro/blog/decliner",
        path="/blog/decliner",
        page_type="cms_blog",
        title="Old Title | opus.pro",
        last_updated_at=datetime.now(UTC),
    )
    session.add(page)
    await session.flush()
    flag = Flag(
        page_id=page.id,
        flag_type=FlagType.RANKING_DECAY.value,
        severity=Severity.HIGH.value,
        score=score,
        status=FlagStatus.OPEN.value,
        evidence={"queries": [{"query": "ai video editor", "delta": 8.0}]},
    )
    session.add(flag)
    await session.flush()
    return page, flag


async def test_generates_persists_and_audits(session):
    page, flag = await _page_with_open_flag(session)
    await session.flush()

    result = await generate_for_open_flags(session, engine=MockSuggestionEngine())
    await session.commit()
    assert result["generated"] == 1

    sugg = (await session.execute(select(Suggestion))).scalar_one()
    assert sugg.status == SuggestionStatus.PROPOSED.value
    assert sugg.version == 1
    assert sugg.flag_id == flag.id
    assert any(r["type"] == "title" for r in sugg.recommendations)
    assert "ai video editor" in sugg.suggested_title.lower()

    events = (
        await session.execute(
            select(ReviewEvent).where(ReviewEvent.entity_type == "suggestion")
        )
    ).scalars().all()
    assert len(events) == 1


async def test_skips_flags_with_active_suggestion(session):
    await _page_with_open_flag(session)
    await session.flush()
    await generate_for_open_flags(session, engine=MockSuggestionEngine())
    await session.commit()

    # Second run should find nothing new to generate.
    again = await generate_for_open_flags(session, engine=MockSuggestionEngine())
    await session.commit()
    assert again["generated"] == 0
    assert (await session.execute(select(func.count()).select_from(Suggestion))).scalar_one() == 1


async def test_below_cutoff_is_skipped(session):
    await _page_with_open_flag(session, score=10.0)  # below default cutoff (55)
    await session.flush()
    result = await generate_for_open_flags(session, engine=MockSuggestionEngine())
    await session.commit()
    assert result["generated"] == 0
