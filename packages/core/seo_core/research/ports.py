"""Port for SERP research providers (DataForSEO in prod, fixtures offline)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from seo_core.research.records import SerpResponse


@runtime_checkable
class SerpResearchClient(Protocol):
    name: str

    async def serp(self, keyword: str, limit: int) -> SerpResponse: ...
