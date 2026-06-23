"""On-demand optimization (research-grounded AEO) + cost estimate + Webflow staging."""

from __future__ import annotations

import os
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from seo_core.config import get_settings
from seo_core.db.models import Flag, Page, ResearchSnapshot, ReviewEvent, Suggestion, WebflowPush
from seo_core.enums import FlagStatus, FlagType, Severity, SuggestionStatus
from seo_core.publish.service import ApplyError, apply_to_webflow
from seo_core.publish.webflow import FixtureWebflowWriter
from seo_core.research.fixtures import FixtureSerpClient
from seo_core.suggestions.generate import (
    MockSuggestionEngine,
    estimate_optimization,
    optimize_pages,
)

pytestmark = pytest.mark.skipif(
    os.getenv("DB_TESTS") != "1", reason="needs a running Postgres and DB_TESTS=1"
)


async def _page_with_flag(session) -> tuple[Page, Flag]:
    page = Page(
        canonical_url="https://opus.pro/blog/ai-video-editor",
        path="/blog/ai-video-editor",
        page_type="cms_blog",
        title="AI Video Editor | opus.pro",
        meta_description="old meta",
        last_updated_at=datetime.now(UTC),
        webflow_collection_id="demo_collection",
        webflow_item_id="demo_ai-video-editor",
    )
    session.add(page)
    await session.flush()
    flag = Flag(
        page_id=page.id,
        flag_type=FlagType.RANKING_DECAY.value,
        severity=Severity.HIGH.value,
        score=80.0,
        status=FlagStatus.OPEN.value,
        evidence={"queries": [{"query": "ai video editor", "delta": 8.0}]},
    )
    session.add(flag)
    await session.flush()
    return page, flag


async def test_optimize_grounds_in_research_and_populates_aeo(session):
    page, _ = await _page_with_flag(session)
    settings = get_settings()

    result = await optimize_pages(
        session,
        [page.id],
        settings,
        engine=MockSuggestionEngine(),
        serp_client=FixtureSerpClient(settings),
    )
    await session.commit()
    assert result["optimized"] == 1

    sugg = (await session.execute(select(Suggestion))).scalar_one()
    assert sugg.aeo is not None
    assert len(sugg.aeo["key_takeaways"]) >= 1
    assert len(sugg.aeo["faqs"]) >= 1  # derived from People-Also-Ask
    assert "FAQPage" in sugg.aeo["schema_markup"]
    assert sugg.research is not None and sugg.research[0]["keyword"] == "ai video editor"

    # Research was cached for reuse.
    snaps = (await session.execute(select(func.count()).select_from(ResearchSnapshot))).scalar_one()
    assert snaps == 1


async def test_estimate_is_zero_serp_cost_with_fixture_provider(session):
    page, _ = await _page_with_flag(session)
    est = await estimate_optimization(session, [page.id])
    assert est["pages"] == 1
    assert est["serp_calls"] == 1  # one keyword, not yet cached
    assert est["est_serp_cost_usd"] == 0.0  # fixture provider → no spend
    assert est["est_llm_cost_usd"] > 0
    assert est["research_source"] == "fixture-serp"


async def test_apply_requires_approval_then_stages_to_webflow(session):
    page, _ = await _page_with_flag(session)
    settings = get_settings()
    await optimize_pages(
        session, [page.id], settings,
        engine=MockSuggestionEngine(), serp_client=FixtureSerpClient(settings),
    )
    await session.commit()
    sugg = (await session.execute(select(Suggestion))).scalar_one()

    # Proposed (not approved) → rejected.
    with pytest.raises(ApplyError):
        await apply_to_webflow(session, sugg.id, user="me@opus.pro", writer=FixtureWebflowWriter())

    sugg.status = SuggestionStatus.APPROVED.value
    await session.flush()

    push = await apply_to_webflow(
        session, sugg.id, user="me@opus.pro", settings=settings, writer=FixtureWebflowWriter()
    )
    await session.commit()
    assert push.status == "staged"
    assert push.published is False
    assert "name" in push.fields and "post-body" in push.fields  # title + body staged
    assert "Key takeaways" in push.fields["post-body"]  # AEO appended to existing body

    pushes = (await session.execute(select(func.count()).select_from(WebflowPush))).scalar_one()
    assert pushes == 1
    applied = (
        await session.execute(select(ReviewEvent).where(ReviewEvent.action == "applied"))
    ).scalars().all()
    assert len(applied) == 1
