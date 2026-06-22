"""Fixture-backed clients that replay recorded JSON, so the whole pipeline runs
offline (and adapter parsing is testable) before real credentials exist.

Fixture files (under ``settings.fixtures_dir``) hold source-shaped rows and are run
through the same pure parsers the real adapters use:

* ``webflow_pages.json`` — list of PageRecord dicts
* ``gsc_pages.json`` / ``gsc_queries.json`` — raw GSC API rows (``{"keys": [...], ...}``)
* ``ga4.json`` — normalized GA4 rows (``{"path","date","sessions",...}``)
* ``semrush.json`` — list of ``{"url","ranked_keywords","avg_kw_position","est_traffic"}``
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from seo_core.config import Settings
from seo_core.enums import PageType, Source
from seo_core.ingestion.ga4 import report_to_records
from seo_core.ingestion.gsc import page_rows_to_records, query_rows_to_records
from seo_core.ingestion.records import MetricRecord, PageRecord, QueryMetricRecord


def _load(settings: Settings, name: str) -> list:
    path = Path(settings.fixtures_dir) / name
    return json.loads(path.read_text()) if path.exists() else []


def _in_range(day: str, start: date, end: date) -> bool:
    d = date.fromisoformat(day) if "-" in day else datetime.strptime(day, "%Y%m%d").date()
    return start <= d <= end


class FixtureWebflowClient:
    def __init__(self, settings: Settings):
        self._s = settings

    async def list_pages(self) -> list[PageRecord]:
        records = []
        for row in _load(self._s, "webflow_pages.json"):
            records.append(
                PageRecord(
                    raw_url=row["raw_url"],
                    page_type=PageType(row.get("page_type", "cms_blog")),
                    title=row.get("title"),
                    published_at=_dt(row.get("published_at")),
                    last_updated_at=_dt(row.get("last_updated_at")),
                    webflow_item_id=row.get("webflow_item_id"),
                )
            )
        return records


class FixtureGscClient:
    def __init__(self, settings: Settings):
        self._s = settings

    async def fetch_page_metrics(self, start: date, end: date) -> list[MetricRecord]:
        rows = [r for r in _load(self._s, "gsc_pages.json") if _in_range(r["keys"][1], start, end)]
        return page_rows_to_records(rows)

    async def fetch_query_metrics(
        self, start: date, end: date, pages: list[str]
    ) -> list[QueryMetricRecord]:
        rows = [
            r for r in _load(self._s, "gsc_queries.json") if _in_range(r["keys"][2], start, end)
        ]
        return query_rows_to_records(rows)


class FixtureGa4Client:
    def __init__(self, settings: Settings):
        self._s = settings

    async def fetch_page_metrics(self, start: date, end: date) -> list[MetricRecord]:
        rows = [r for r in _load(self._s, "ga4.json") if _in_range(r["date"], start, end)]
        return report_to_records(rows)


class FixtureSemrushClient:
    def __init__(self, settings: Settings):
        self._s = settings

    async def fetch_url_metrics(self, urls: list[str], as_of: date) -> list[MetricRecord]:
        wanted = set(urls)
        return [
            MetricRecord(
                source=Source.SEMRUSH,
                raw_url=row["url"],
                metric_date=as_of,
                ranked_keywords=row.get("ranked_keywords"),
                avg_kw_position=row.get("avg_kw_position"),
                est_traffic=row.get("est_traffic"),
            )
            for row in _load(self._s, "semrush.json")
            if not wanted or row["url"] in wanted
        ]


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
