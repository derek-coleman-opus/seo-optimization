"""Suggestion generation: engines (mock + Anthropic Batch), cost accounting, persistence.

Flow: pick open flags above the score cutoff that lack an active suggestion → build a
:class:`PageContext` each → engine generates structured suggestions → persist with
version bump + provenance, superseding prior versions, and an audit event.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import Settings, get_settings
from seo_core.db.models import (
    Flag,
    Page,
    QueryMetricDaily,
    ResearchSnapshot,
    ReviewEvent,
    Suggestion,
)
from seo_core.enums import FlagStatus, ReviewAction, SuggestionStatus
from seo_core.research.factory import build_serp_client
from seo_core.research.ports import SerpResearchClient
from seo_core.research.service import gather_research
from seo_core.suggestions.prompt import SYSTEM_RUBRIC, PageContext, build_user_block
from seo_core.suggestions.schema import (
    DataPoint,
    FaqItem,
    ImageSuggestion,
    OptimizationSuggestion,
    Recommendation,
)

# Per-1M-token (input, output) list prices.
PRICING = {
    "claude-opus-4-8": (5.0, 25.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
}


def estimate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    batch: bool = True,
) -> float:
    in_rate, out_rate = PRICING.get(model, (0.0, 0.0))
    fresh_in = max(input_tokens - cache_read_tokens, 0)
    cost = (
        fresh_in / 1e6 * in_rate
        + cache_read_tokens / 1e6 * in_rate * 0.1  # cached reads ~0.1x
        + output_tokens / 1e6 * out_rate
    )
    return round(cost * (0.5 if batch else 1.0), 6)


@dataclass
class GenerationResult:
    suggestion: OptimizationSuggestion
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cost_usd: float = 0.0
    batch_id: str | None = None


class SuggestionEngine(Protocol):
    model: str

    async def generate(self, contexts: list[PageContext]) -> dict[str, GenerationResult]: ...


class MockSuggestionEngine:
    """Deterministic engine for offline runs and tests (no API, no cost)."""

    model = "mock"

    async def generate(self, contexts: list[PageContext]) -> dict[str, GenerationResult]:
        out: dict[str, GenerationResult] = {}
        for ctx in contexts:
            primary = _primary_query(ctx)
            base_title = (ctx.title or "Page").split("|")[0].strip()[:48]
            paa = ctx.research[0].get("people_also_ask", []) if ctx.research else []
            gaps = ctx.research[0].get("common_headings", []) if ctx.research else []
            suggestion = OptimizationSuggestion(
                suggested_title=f"{primary.title()} | {base_title}"[:60],
                suggested_meta=(
                    f"{primary.capitalize()} — updated for 2026 with practical, "
                    f"up-to-date guidance from opus.pro."
                )[:155],
                summary=(
                    f"Flagged {ctx.flag_type}; refresh the page to recover rankings for "
                    f"'{primary}'."
                ),
                recommendations=[
                    Recommendation(
                        type="title",
                        priority="high",
                        detail=f"Lead the <title> with the declining query '{primary}'.",
                        target_queries=[primary],
                    ),
                    Recommendation(
                        type="content_gap",
                        priority="medium",
                        detail=(
                            f"Cover gaps competitors rank for: {', '.join(gaps[:3])}."
                            if gaps
                            else f"Add a section answering the top questions about {primary}."
                        ),
                        target_queries=[primary],
                    ),
                    Recommendation(
                        type="freshness",
                        priority="medium",
                        detail="Update year references, stats, and product details to 2026.",
                    ),
                ],
                key_takeaways=[
                    f"{primary.capitalize()} matters because it drives qualified search traffic.",
                    "This page was refreshed in 2026 with current guidance.",
                    "See the FAQ below for quick answers.",
                ],
                faqs=[
                    FaqItem(question=q, answer=f"Short answer about {primary}.")
                    for q in paa[:3]
                ],
                image_suggestions=[
                    ImageSuggestion(
                        placement="near the top, after the intro",
                        alt_text=f"Diagram explaining {primary}",
                        caption=f"How {primary} works.",
                        rationale="Competitors use a visual here; improves engagement and AEO.",
                    )
                ],
                data_points=[
                    DataPoint(claim=f"Add a recent statistic about {primary}.", source_url="")
                ],
                schema_markup=["Article", "FAQPage"],
            )
            out[ctx.custom_id()] = GenerationResult(suggestion=suggestion, model=self.model)
        return out


class AnthropicBatchEngine:
    """Real engine: Batch API + prompt caching on the shared rubric + structured output."""

    def __init__(self, settings: Settings):
        self._s = settings
        self.model = settings.suggestion_model

    async def generate(self, contexts: list[PageContext]) -> dict[str, GenerationResult]:
        import asyncio

        from anthropic import AsyncAnthropic
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request

        client = AsyncAnthropic(api_key=self._s.anthropic_api_key)
        system = [
            {
                "type": "text",
                "text": SYSTEM_RUBRIC,
                "cache_control": {"type": "ephemeral"},  # cached prefix across all pages
            }
        ]
        requests = [
            Request(
                custom_id=ctx.custom_id(),
                params=MessageCreateParamsNonStreaming(
                    model=self.model,
                    max_tokens=1500,
                    system=system,
                    messages=[{"role": "user", "content": build_user_block(ctx)}],
                    output_config={"format": OptimizationSuggestion},
                ),
            )
            for ctx in contexts
        ]
        batch = await client.messages.batches.create(requests=requests)

        while True:
            batch = await client.messages.batches.retrieve(batch.id)
            if batch.processing_status == "ended":
                break
            await asyncio.sleep(15)

        out: dict[str, GenerationResult] = {}
        async for entry in await client.messages.batches.results(batch.id):
            if entry.result.type != "succeeded":
                continue
            msg = entry.result.message
            text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
            usage = msg.usage
            cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
            out[entry.custom_id] = GenerationResult(
                suggestion=OptimizationSuggestion.model_validate_json(text),
                model=self.model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=cache_read,
                cost_usd=estimate_cost(
                    self.model, usage.input_tokens, usage.output_tokens, cache_read, batch=True
                ),
                batch_id=batch.id,
            )
        return out


def build_engine(settings: Settings | None = None) -> SuggestionEngine:
    settings = settings or get_settings()
    if settings.anthropic_api_key:
        return AnthropicBatchEngine(settings)
    return MockSuggestionEngine()


def _primary_query(ctx: PageContext) -> str:
    slipping = ctx.evidence.get("queries") or []
    if slipping:
        return slipping[0].get("query", "your topic")
    if ctx.top_queries:
        return ctx.top_queries[0].get("query", "your topic")
    return "your topic"


async def _top_queries(session: AsyncSession, page_id: int, as_of_days: int = 28) -> list[dict]:
    since = datetime.now(UTC).date() - timedelta(days=as_of_days + 3)
    rows = (
        await session.execute(
            select(
                QueryMetricDaily.query,
                func.sum(QueryMetricDaily.clicks),
                func.sum(QueryMetricDaily.impressions),
                func.avg(QueryMetricDaily.avg_position),
            )
            .where(QueryMetricDaily.page_id == page_id, QueryMetricDaily.metric_date >= since)
            .group_by(QueryMetricDaily.query)
            .order_by(func.sum(QueryMetricDaily.impressions).desc())
            .limit(10)
        )
    ).all()
    return [
        {"query": q, "clicks": c, "impressions": i, "position": round(p, 1) if p else None}
        for q, c, i, p in rows
    ]


def _build_context(
    page: Page,
    flag: Flag | None,
    top_queries: list[dict],
    research: list[dict] | None = None,
) -> PageContext:
    return PageContext(
        page_id=page.id,
        url=page.canonical_url,
        flag_id=flag.id if flag else None,
        flag_type=flag.flag_type if flag else "manual",
        title=page.title,
        meta_description=page.meta_description,
        h1=page.h1,
        word_count=page.word_count,
        published_at=page.published_at.date() if page.published_at else None,
        last_updated_at=page.last_updated_at.date() if page.last_updated_at else None,
        evidence=flag.evidence if flag and flag.evidence else {},
        top_queries=top_queries,
        research=research or [],
    )


async def _persist(session: AsyncSession, ctx: PageContext, res: GenerationResult) -> None:
    next_version = (
        await session.scalar(
            select(func.coalesce(func.max(Suggestion.version), 0)).where(
                Suggestion.page_id == ctx.page_id
            )
        )
    ) + 1
    # Supersede any prior active suggestions for this page.
    prior = (
        await session.execute(
            select(Suggestion).where(
                Suggestion.page_id == ctx.page_id,
                Suggestion.status.in_(
                    [SuggestionStatus.PROPOSED.value, SuggestionStatus.EDITED.value]
                ),
            )
        )
    ).scalars().all()
    for p in prior:
        p.status = SuggestionStatus.SUPERSEDED.value

    s = res.suggestion
    suggestion = Suggestion(
        page_id=ctx.page_id,
        flag_id=ctx.flag_id,
        version=next_version,
        status=SuggestionStatus.PROPOSED.value,
        suggested_title=s.suggested_title,
        suggested_meta=s.suggested_meta,
        summary=s.summary,
        recommendations=[r.model_dump() for r in s.recommendations],
        internal_link_targets=[link.model_dump() for link in s.internal_link_targets],
        aeo={
            "key_takeaways": s.key_takeaways,
            "faqs": [f.model_dump() for f in s.faqs],
            "image_suggestions": [i.model_dump() for i in s.image_suggestions],
            "data_points": [d.model_dump() for d in s.data_points],
            "schema_markup": s.schema_markup,
        },
        research=ctx.research or None,
        model=res.model,
        input_tokens=res.input_tokens,
        output_tokens=res.output_tokens,
        cache_read_tokens=res.cache_read_tokens,
        cost_usd=res.cost_usd,
        batch_id=res.batch_id,
        custom_id=ctx.custom_id(),
        generated_at=datetime.now(UTC),
    )
    session.add(suggestion)
    await session.flush()
    session.add(
        ReviewEvent(
            entity_type="suggestion",
            entity_id=suggestion.id,
            page_id=ctx.page_id,
            user_email="system",
            action=ReviewAction.CREATED.value,
            to_status=SuggestionStatus.PROPOSED.value,
            detail={"version": next_version, "model": res.model},
        )
    )


async def generate_for_open_flags(
    session: AsyncSession,
    settings: Settings | None = None,
    *,
    limit: int | None = None,
    engine: SuggestionEngine | None = None,
    page_id: int | None = None,
    force: bool = False,
) -> dict:
    """Generate suggestions for open flags above the score cutoff lacking an active one.

    ``page_id`` restricts to one page and ``force`` regenerates even if an active
    suggestion exists (used by the dashboard's per-page regenerate action).
    """
    settings = settings or get_settings()
    engine = engine or build_engine(settings)

    conditions = [
        Flag.status == FlagStatus.OPEN.value,
        Flag.score >= settings.suggestion_score_cutoff,
    ]
    if page_id is not None:
        conditions.append(Flag.page_id == page_id)
    flags = (
        await session.execute(select(Flag).where(*conditions).order_by(Flag.score.desc()))
    ).scalars().all()

    # Suggestions are reviewed per page, so generate at most one per page per run,
    # driven by the page's highest-scoring flag (flags are ordered by score desc).
    contexts: list[PageContext] = []
    seen_pages: set[int] = set()
    for flag in flags:
        if flag.page_id in seen_pages:
            continue
        seen_pages.add(flag.page_id)
        active = await session.scalar(
            select(func.count())
            .select_from(Suggestion)
            .where(
                Suggestion.page_id == flag.page_id,
                Suggestion.status.in_(
                    [
                        SuggestionStatus.PROPOSED.value,
                        SuggestionStatus.EDITED.value,
                        SuggestionStatus.APPROVED.value,
                    ]
                ),
            )
        )
        if active and not force:
            continue
        page = await session.get(Page, flag.page_id)
        if page is None:
            continue
        contexts.append(_build_context(page, flag, await _top_queries(session, flag.page_id)))
        if limit and len(contexts) >= limit:
            break

    if not contexts:
        return {"generated": 0, "model": engine.model, "cost_usd": 0.0}

    results = await engine.generate(contexts)
    for ctx in contexts:
        res = results.get(ctx.custom_id())
        if res is not None:
            await _persist(session, ctx, res)

    return {
        "generated": len(results),
        "model": engine.model,
        "cost_usd": round(sum(r.cost_usd for r in results.values()), 4),
    }


# --- On-demand, cost-aware optimization (research-grounded, selected pages) ---


def _keywords_for(page: Page, flag: Flag | None, top_queries: list[dict]) -> list[str]:
    """Target keywords for research: slipping queries first, then top queries by impressions."""
    candidates: list[str] = []
    if flag and flag.evidence:
        for q in flag.evidence.get("queries", []):
            if q.get("query"):
                candidates.append(q["query"])
    candidates += [q["query"] for q in top_queries if q.get("query")]

    seen: set[str] = set()
    out: list[str] = []
    for k in candidates:
        kk = k.strip()
        if kk and kk.lower() not in seen:
            seen.add(kk.lower())
            out.append(kk)
    if not out and page.title:
        out = [page.title]
    return out


async def _top_active_flag(session: AsyncSession, page_id: int) -> Flag | None:
    return await session.scalar(
        select(Flag)
        .where(
            Flag.page_id == page_id,
            Flag.status.in_([FlagStatus.OPEN.value, FlagStatus.IN_REVIEW.value]),
        )
        .order_by(Flag.score.desc())
        .limit(1)
    )


async def optimize_pages(
    session: AsyncSession,
    page_ids: list[int],
    settings: Settings | None = None,
    *,
    engine: SuggestionEngine | None = None,
    serp_client: SerpResearchClient | None = None,
) -> dict:
    """Run competitor research + AEO suggestion generation for the SELECTED pages only.

    This is the expensive, on-demand path (DataForSEO + Claude). Detection/flagging runs
    automatically; optimization never runs site-wide on its own.
    """
    settings = settings or get_settings()
    engine = engine or build_engine(settings)
    serp_client = serp_client or build_serp_client(settings)

    contexts: list[PageContext] = []
    for page_id in page_ids:
        page = await session.get(Page, page_id)
        if page is None:
            continue
        flag = await _top_active_flag(session, page_id)
        top_q = await _top_queries(session, page_id)
        keywords = _keywords_for(page, flag, top_q)
        research = await gather_research(session, page_id, keywords, settings, serp_client)
        contexts.append(_build_context(page, flag, top_q, research))

    if not contexts:
        return {"optimized": 0, "model": engine.model, "cost_usd": 0.0}

    results = await engine.generate(contexts)
    for ctx in contexts:
        res = results.get(ctx.custom_id())
        if res is not None:
            await _persist(session, ctx, res)

    return {
        "optimized": len(results),
        "model": engine.model,
        "research_source": serp_client.name,
        "cost_usd": round(sum(r.cost_usd for r in results.values()), 4),
    }


async def estimate_optimization(
    session: AsyncSession, page_ids: list[int], settings: Settings | None = None
) -> dict:
    """Pre-run cost estimate for the cost gate: SERP calls (minus fresh cache) + LLM."""
    settings = settings or get_settings()
    cutoff = datetime.now(UTC) - timedelta(days=settings.research_cache_days)
    live_serp = bool(settings.dataforseo_login and settings.dataforseo_password)

    pages = 0
    serp_calls = 0
    for page_id in page_ids:
        page = await session.get(Page, page_id)
        if page is None:
            continue
        pages += 1
        flag = await _top_active_flag(session, page_id)
        top_q = await _top_queries(session, page_id)
        keywords = _keywords_for(page, flag, top_q)[: settings.optimize_max_queries_per_page]
        for kw in keywords:
            snap = await session.scalar(
                select(ResearchSnapshot).where(
                    ResearchSnapshot.page_id == page_id, ResearchSnapshot.keyword == kw
                )
            )
            if not (snap is not None and snap.fetched_at >= cutoff):
                serp_calls += 1

    serp_cost = round(serp_calls * settings.dataforseo_cost_per_serp, 4) if live_serp else 0.0
    per_page_llm = estimate_cost(
        settings.suggestion_model,
        settings.optimize_est_input_tokens,
        settings.optimize_est_output_tokens,
        0,
        batch=True,
    )
    llm_cost = round(per_page_llm * pages, 4)
    return {
        "pages": pages,
        "serp_calls": serp_calls,
        "est_serp_cost_usd": serp_cost,
        "est_llm_cost_usd": llm_cost,
        "est_total_usd": round(serp_cost + llm_cost, 4),
        "model": settings.suggestion_model,
        "research_source": "dataforseo" if live_serp else "fixture-serp",
    }
