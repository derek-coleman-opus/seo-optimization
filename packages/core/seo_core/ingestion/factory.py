"""Build the set of source clients, choosing real vs fixture by available credentials.

This is the one place that decides "are we hitting live APIs or replaying fixtures?",
so the jobs and tests stay agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass

from seo_core.config import Settings
from seo_core.ingestion.ports import Ga4Client, GscClient, SemrushClient, WebflowClient


@dataclass
class Clients:
    webflow: WebflowClient
    gsc: GscClient
    ga4: Ga4Client
    semrush: SemrushClient


def build_clients(settings: Settings) -> Clients:
    from seo_core.ingestion import fixtures

    if settings.webflow_api_token:
        from seo_core.ingestion.webflow import WebflowApiClient

        webflow: WebflowClient = WebflowApiClient(settings)
    else:
        webflow = fixtures.FixtureWebflowClient(settings)

    if settings.gsc_service_account_file:
        from seo_core.ingestion.gsc import GscApiClient

        gsc: GscClient = GscApiClient(settings)
    else:
        gsc = fixtures.FixtureGscClient(settings)

    if settings.ga4_service_account_file:
        from seo_core.ingestion.ga4 import Ga4ApiClient

        ga4: Ga4Client = Ga4ApiClient(settings)
    else:
        ga4 = fixtures.FixtureGa4Client(settings)

    if settings.semrush_api_key:
        from seo_core.ingestion.semrush_api import SemrushApiClient

        semrush: SemrushClient = SemrushApiClient(settings)
    else:
        semrush = fixtures.FixtureSemrushClient(settings)

    return Clients(webflow=webflow, gsc=gsc, ga4=ga4, semrush=semrush)
