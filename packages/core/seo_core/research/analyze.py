"""Aggregate a SERP response (+ optionally fetched competitor pages) into model-ready
research for one keyword."""

from __future__ import annotations

from collections import Counter

from seo_core.config import Settings
from seo_core.content.fetch import fetch_content
from seo_core.research.ports import SerpResearchClient
from seo_core.research.records import CompetitorAnalysis, CompetitorPage


async def analyze_keyword(
    client: SerpResearchClient,
    keyword: str,
    settings: Settings,
    *,
    fetch_competitors: bool = True,
    max_pages: int = 4,
) -> CompetitorAnalysis:
    resp = await client.serp(keyword, settings.serp_top_n)

    pages: list[CompetitorPage] = []
    if fetch_competitors:
        for r in resp.results[:max_pages]:
            try:
                content = await fetch_content(r.url, timeout=12.0)
            except Exception:
                continue  # competitor blocked/slow → skip, don't fail the run
            pages.append(
                CompetitorPage(
                    url=r.url,
                    title=content.title,
                    h1=content.h1,
                    headings=content.headings[:12],
                    word_count=content.word_count,
                )
            )

    counter: Counter[str] = Counter()
    for p in pages:
        for h in p.headings:
            counter[h.strip()] += 1
    common = [h for h, n in counter.most_common(10) if n >= 1]
    word_counts = [p.word_count for p in pages if p.word_count]
    avg_wc = round(sum(word_counts) / len(word_counts), 0) if word_counts else 0.0

    return CompetitorAnalysis(
        keyword=keyword,
        results=resp.results,
        competitor_pages=pages,
        people_also_ask=resp.people_also_ask,
        related_searches=resp.related_searches,
        common_headings=common,
        avg_word_count=avg_wc,
    )
