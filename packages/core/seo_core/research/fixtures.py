"""Fixture SERP client — replays recorded DataForSEO results, or synthesizes a
plausible response, so the optimization step runs offline and in tests."""

from __future__ import annotations

import json
from pathlib import Path

from seo_core.config import Settings
from seo_core.research.records import SerpResponse, SerpResult


class FixtureSerpClient:
    name = "fixture-serp"

    def __init__(self, settings: Settings):
        self._s = settings

    async def serp(self, keyword: str, limit: int) -> SerpResponse:
        path = Path(self._s.fixtures_dir) / "dataforseo_serp.json"
        data = json.loads(path.read_text()) if path.exists() else {}
        entry = data.get(keyword)
        if entry:
            return SerpResponse(
                keyword=keyword,
                results=[SerpResult(**r) for r in entry.get("results", [])][:limit],
                people_also_ask=entry.get("people_also_ask", []),
                related_searches=entry.get("related_searches", []),
            )
        # Synthesized fallback so an offline demo still yields non-empty research.
        return SerpResponse(
            keyword=keyword,
            results=[
                SerpResult(
                    rank=i + 1,
                    url=f"https://competitor{i + 1}.example/{keyword.replace(' ', '-')}",
                    title=f"{keyword.title()} — Guide {i + 1}",
                    description=f"A top-ranking resource about {keyword}.",
                )
                for i in range(min(limit, 5))
            ],
            people_also_ask=[
                f"What is {keyword}?",
                f"How do I improve {keyword}?",
                f"What are the best tools for {keyword}?",
            ],
            related_searches=[f"{keyword} examples", f"{keyword} best practices 2026"],
        )
