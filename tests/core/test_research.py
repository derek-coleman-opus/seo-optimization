from seo_core.config import get_settings
from seo_core.research.analyze import analyze_keyword
from seo_core.research.dataforseo import parse_serp
from seo_core.research.records import SerpResponse, SerpResult


def test_parse_serp_extracts_organic_paa_and_related():
    result = {
        "items": [
            {"type": "organic", "rank_group": 1, "url": "https://a.com", "title": "A",
             "description": "desc a"},
            {"type": "organic", "rank_group": 2, "url": "https://b.com", "title": "B"},
            {"type": "people_also_ask", "items": [
                {"title": "What is X?"}, {"title": "How to X?"}]},
            {"type": "related_searches", "items": ["x tips", "x 2026"]},
        ]
    }
    resp = parse_serp(result, "x")
    assert [r.rank for r in resp.results] == [1, 2]
    assert resp.results[0].url == "https://a.com"
    assert resp.people_also_ask == ["What is X?", "How to X?"]
    assert resp.related_searches == ["x tips", "x 2026"]


class _StubClient:
    name = "stub"

    def __init__(self, resp: SerpResponse):
        self._resp = resp

    async def serp(self, keyword: str, limit: int) -> SerpResponse:
        return self._resp


async def test_analyze_keyword_without_fetch_uses_serp_only():
    resp = SerpResponse(
        keyword="ai video editor",
        results=[SerpResult(rank=1, url="https://x.com", title="X", description="d")],
        people_also_ask=["What is an AI video editor?"],
        related_searches=["best ai video editor"],
    )
    analysis = await analyze_keyword(
        _StubClient(resp), "ai video editor", get_settings(), fetch_competitors=False
    )
    assert analysis.keyword == "ai video editor"
    assert len(analysis.results) == 1
    assert analysis.people_also_ask == ["What is an AI video editor?"]
    payload = analysis.to_payload()
    assert payload["related_searches"] == ["best ai video editor"]
