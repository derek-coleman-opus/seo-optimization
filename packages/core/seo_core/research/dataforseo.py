"""DataForSEO SERP adapter (Google Organic — Live Advanced).

One call returns the organic top-N plus People-Also-Ask questions and related
searches. ``parse_serp`` is pure and unit-tested; the client adds auth + the POST.
"""

from __future__ import annotations

from seo_core.config import Settings
from seo_core.research.records import SerpResponse, SerpResult

SERP_URL = "https://api.dataforseo.com/v3/serp/google/organic/live/advanced"


def parse_serp(result: dict, keyword: str) -> SerpResponse:
    items = result.get("items") or []
    results: list[SerpResult] = []
    paa: list[str] = []
    related: list[str] = []
    for it in items:
        kind = it.get("type")
        if kind == "organic":
            results.append(
                SerpResult(
                    rank=it.get("rank_group") or it.get("rank_absolute") or len(results) + 1,
                    url=it.get("url", ""),
                    title=it.get("title", "") or "",
                    description=it.get("description", "") or "",
                )
            )
        elif kind == "people_also_ask":
            for sub in it.get("items") or []:
                q = sub.get("title")
                if q:
                    paa.append(q)
        elif kind == "related_searches":
            for sub in it.get("items") or []:
                if isinstance(sub, str):
                    related.append(sub)
                elif isinstance(sub, dict) and sub.get("title"):
                    related.append(sub["title"])
    return SerpResponse(
        keyword=keyword, results=results, people_also_ask=paa, related_searches=related
    )


class DataForSeoClient:
    name = "dataforseo"

    def __init__(self, settings: Settings):
        self._s = settings

    async def serp(self, keyword: str, limit: int) -> SerpResponse:
        import base64

        import httpx

        token = base64.b64encode(
            f"{self._s.dataforseo_login}:{self._s.dataforseo_password}".encode()
        ).decode()
        body = [
            {
                "keyword": keyword,
                "location_code": self._s.dataforseo_location_code,
                "language_code": self._s.dataforseo_language_code,
                "depth": limit,
            }
        ]
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                SERP_URL,
                headers={"Authorization": f"Basic {token}", "Content-Type": "application/json"},
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()
        tasks = data.get("tasks") or []
        result = (tasks[0].get("result") or [{}])[0] if tasks else {}
        return parse_serp(result, keyword)
