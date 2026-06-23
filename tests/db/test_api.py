"""API integration test: queue, detail, and the review actions (dismiss/approve) with
the audit trail — exercised over ASGI against the live DB."""

from __future__ import annotations

import os
from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport
from sqlalchemy import select

from seo_api.main import app
from seo_core.db.models import Flag, Page, ReviewEvent, Suggestion
from seo_core.enums import FlagStatus, FlagType, Severity, SuggestionStatus

pytestmark = pytest.mark.skipif(
    os.getenv("DB_TESTS") != "1", reason="needs a running Postgres and DB_TESTS=1"
)


async def _seed(session) -> tuple[int, int, int]:
    page = Page(
        canonical_url="https://opus.pro/blog/x",
        path="/blog/x",
        page_type="cms_blog",
        title="X",
        last_updated_at=datetime.now(UTC),
    )
    session.add(page)
    await session.flush()
    flag = Flag(
        page_id=page.id,
        flag_type=FlagType.TRAFFIC_DECAY.value,
        severity=Severity.HIGH.value,
        score=80.0,
        status=FlagStatus.OPEN.value,
        evidence={"pct_change": -0.6},
    )
    session.add(flag)
    await session.flush()
    sugg = Suggestion(
        page_id=page.id,
        flag_id=flag.id,
        version=1,
        status=SuggestionStatus.PROPOSED.value,
        suggested_title="Better Title",
        recommendations=[{"type": "title", "priority": "high", "detail": "x"}],
    )
    session.add(sugg)
    await session.commit()
    return page.id, flag.id, sugg.id


async def test_queue_detail_and_review_actions(session):
    page_id, flag_id, sugg_id = await _seed(session)
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Queue
        r = await client.get("/flags")
        assert r.status_code == 200
        items = r.json()
        assert any(it["id"] == flag_id and it["score"] == 80.0 for it in items)

        # Detail
        r = await client.get(f"/pages/{page_id}")
        assert r.status_code == 200
        detail = r.json()
        assert detail["page"]["path"] == "/blog/x"
        assert len(detail["suggestions"]) == 1

        # Edit suggestion (human edit kept separate from AI original)
        r = await client.post(f"/suggestions/{sugg_id}/edit", json={"title": "Edited Title"})
        assert r.status_code == 200
        assert r.json()["edited_title"] == "Edited Title"
        assert r.json()["suggested_title"] == "Better Title"  # AI original preserved

        # Approve → suggestion approved + driving flag actioned
        r = await client.post(f"/suggestions/{sugg_id}/approve")
        assert r.status_code == 200
        assert r.json()["status"] == SuggestionStatus.APPROVED.value

    # Flag actioned, and the audit trail recorded the transitions.
    flag = await session.get(Flag, flag_id)
    await session.refresh(flag)
    assert flag.status == FlagStatus.ACTIONED.value
    events = (
        await session.execute(select(ReviewEvent).where(ReviewEvent.page_id == page_id))
    ).scalars().all()
    actions = {e.action for e in events}
    assert "edited" in actions and "status_change" in actions
