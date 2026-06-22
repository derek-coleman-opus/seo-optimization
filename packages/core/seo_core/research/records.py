"""Records produced by SERP research and competitor analysis."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SerpResult:
    rank: int
    url: str
    title: str
    description: str = ""


@dataclass
class SerpResponse:
    """One SERP call yields the organic top-N plus 'People Also Ask' and related
    searches — all useful, no extra cost."""

    keyword: str
    results: list[SerpResult] = field(default_factory=list)
    people_also_ask: list[str] = field(default_factory=list)
    related_searches: list[str] = field(default_factory=list)


@dataclass
class CompetitorPage:
    url: str
    title: str | None = None
    h1: str | None = None
    headings: list[str] = field(default_factory=list)
    word_count: int = 0


@dataclass
class CompetitorAnalysis:
    """Aggregated, model-ready research for one keyword."""

    keyword: str
    results: list[SerpResult] = field(default_factory=list)
    competitor_pages: list[CompetitorPage] = field(default_factory=list)
    people_also_ask: list[str] = field(default_factory=list)
    related_searches: list[str] = field(default_factory=list)
    common_headings: list[str] = field(default_factory=list)
    avg_word_count: float = 0.0

    def to_payload(self) -> dict:
        return {
            "keyword": self.keyword,
            "results": [r.__dict__ for r in self.results],
            "competitor_pages": [p.__dict__ for p in self.competitor_pages],
            "people_also_ask": self.people_also_ask,
            "related_searches": self.related_searches,
            "common_headings": self.common_headings,
            "avg_word_count": self.avg_word_count,
        }
