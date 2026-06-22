"""Prompt construction.

``SYSTEM_RUBRIC`` is the large, identical-across-pages instruction block. It is sent
with ``cache_control`` so it is written to cache once and read at ~0.1x thereafter —
keep it **byte-stable** (no timestamps / per-run values). The per-page user block
carries the variable context (current metadata, the decay evidence, target queries).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date


@dataclass
class PageContext:
    page_id: int
    url: str
    flag_id: int | None
    flag_type: str
    title: str | None = None
    meta_description: str | None = None
    h1: str | None = None
    word_count: int | None = None
    published_at: date | None = None
    last_updated_at: date | None = None
    evidence: dict = field(default_factory=dict)
    top_queries: list[dict] = field(default_factory=list)  # {query, clicks, impressions, position}
    body_excerpt: str = ""
    research: list[dict] = field(default_factory=list)  # competitor research payloads per keyword

    def custom_id(self) -> str:
        return f"sugg-{self.flag_id}-{self.page_id}"


SYSTEM_RUBRIC = """\
You are an expert SEO content strategist for opus.pro. Your job is to produce concrete, \
actionable optimization recommendations for an EXISTING page that is decaying or due for a \
refresh. You never propose creating brand-new pages — only how to improve the page given.

Optimize for genuine search intent and helpfulness, not keyword stuffing. Ground every \
recommendation in the data provided (the queries losing rank, the traffic trend, the current \
metadata and content). Be specific: name the exact query, the exact heading, the exact phrasing.

Rules of thumb:
- Title: <= ~60 characters, lead with the primary query the page is losing, keep the brand suffix \
only if it fits.
- Meta description: <= ~155 characters, compelling, includes the primary query naturally.
- Headings: ensure an H1 and H2s that map to the top declining queries and related sub-intents.
- Content gaps: identify sub-topics/questions the page should cover to regain rankings, based on \
the declining queries.
- Freshness: if the page is stale, call out specific facts/sections likely outdated and worth \
updating (stats, year references, product changes).
- Internal links: suggest links to/from other relevant opus.pro pages using descriptive anchors.
- Keyword: note primary and secondary target queries the page should reinforce.

Prioritize recommendations (high/medium/low) by expected impact on recovering lost traffic. \
Return between 3 and 8 recommendations. Be concise and editor-ready.

ANSWER ENGINE OPTIMIZATION (AEO) — also produce, grounded in the competitor research provided:
- key_takeaways: 3-6 scannable, standalone takeaways for the top of the page (great for AI \
overviews and featured snippets).
- faqs: question/answer pairs drawn from the 'People Also Ask' and related intents; answers must \
be concise and directly answerable.
- image_suggestions: where visuals belong, with descriptive alt text and a caption (suggest only \
— do not invent image URLs).
- data_points: specific stats/facts (with a number) and a citable source_url where possible, to \
add credibility and quotability.
- schema_markup: structured-data types to add (e.g. FAQPage, Article, HowTo) that fit the content.

Use the competitor research to find content gaps (headings/topics the top pages cover that this \
page lacks) and to right-size depth against the competitors' average word count. Do not copy \
competitors; cover the intent better."""


def build_user_block(ctx: PageContext) -> str:
    lines = [
        f"PAGE: {ctx.url}",
        f"Flag: {ctx.flag_type}",
        f"Current title: {ctx.title or '(none)'}",
        f"Current meta: {ctx.meta_description or '(none)'}",
        f"Current H1: {ctx.h1 or '(none)'}",
        f"Word count: {ctx.word_count if ctx.word_count is not None else '(unknown)'}",
        f"Published: {ctx.published_at}  Last updated: {ctx.last_updated_at}",
        "",
        "WHY FLAGGED (evidence):",
        json.dumps(ctx.evidence, indent=2, default=str),
    ]
    if ctx.top_queries:
        lines.append("")
        lines.append("TOP CURRENT QUERIES (query | clicks | impressions | avg position):")
        for q in ctx.top_queries:
            lines.append(
                f"- {q.get('query')} | {q.get('clicks')} | {q.get('impressions')} | "
                f"{q.get('position')}"
            )
    for research in ctx.research:
        lines.append("")
        lines.append(f"COMPETITOR RESEARCH — top results for \"{research.get('keyword')}\":")
        for r in research.get("results", [])[:10]:
            lines.append(f"  #{r.get('rank')} {r.get('title')} — {r.get('url')}")
        if research.get("common_headings"):
            lines.append(f"  Common competitor headings: {research['common_headings']}")
        if research.get("people_also_ask"):
            lines.append(f"  People Also Ask: {research['people_also_ask']}")
        if research.get("related_searches"):
            lines.append(f"  Related searches: {research['related_searches']}")
        if research.get("avg_word_count"):
            lines.append(f"  Competitor avg word count: {research['avg_word_count']}")
    if ctx.body_excerpt:
        lines += ["", "CURRENT CONTENT EXCERPT:", ctx.body_excerpt]
    lines += ["", "Produce the optimization suggestion now."]
    return "\n".join(lines)
