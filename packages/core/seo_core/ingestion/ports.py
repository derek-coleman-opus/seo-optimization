"""Client Protocols — the seam that lets prod adapters and prototype/fixture adapters
(e.g. Semrush API vs the Semrush MCP) be swapped by configuration without touching the
ingestion or domain code."""

from __future__ import annotations

from datetime import date
from typing import Protocol, runtime_checkable

from seo_core.ingestion.records import MetricRecord, PageRecord, QueryMetricRecord


@runtime_checkable
class WebflowClient(Protocol):
    async def list_pages(self) -> list[PageRecord]: ...


@runtime_checkable
class GscClient(Protocol):
    async def fetch_page_metrics(self, start: date, end: date) -> list[MetricRecord]: ...

    async def fetch_query_metrics(
        self, start: date, end: date, pages: list[str]
    ) -> list[QueryMetricRecord]: ...


@runtime_checkable
class Ga4Client(Protocol):
    async def fetch_page_metrics(self, start: date, end: date) -> list[MetricRecord]: ...


@runtime_checkable
class SemrushClient(Protocol):
    async def fetch_url_metrics(self, urls: list[str], as_of: date) -> list[MetricRecord]: ...
