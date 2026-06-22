"""Pick the SERP research client: DataForSEO when credentials exist, else fixtures."""

from __future__ import annotations

from seo_core.config import Settings
from seo_core.research.ports import SerpResearchClient


def build_serp_client(settings: Settings) -> SerpResearchClient:
    if settings.dataforseo_login and settings.dataforseo_password:
        from seo_core.research.dataforseo import DataForSeoClient

        return DataForSeoClient(settings)
    from seo_core.research.fixtures import FixtureSerpClient

    return FixtureSerpClient(settings)
