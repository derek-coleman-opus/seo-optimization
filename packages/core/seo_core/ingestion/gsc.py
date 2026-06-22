"""Google Search Console adapter (Search Analytics API).

Pure row-mappers are unit-tested; the client lazily imports the Google SDK and pages
through results. Page-level metrics for all pages; query-level only for pages with
meaningful impressions, capped to the top-N per page (bounds cardinality + quota).
"""

from __future__ import annotations

from datetime import date

from seo_core.config import Settings
from seo_core.enums import Source
from seo_core.ingestion.records import MetricRecord, QueryMetricRecord


def page_rows_to_records(rows: list[dict]) -> list[MetricRecord]:
    """Map GSC rows with keys ['page', 'date'] to MetricRecords."""
    out: list[MetricRecord] = []
    for r in rows:
        page, day = r["keys"][0], r["keys"][1]
        out.append(
            MetricRecord(
                source=Source.GSC,
                raw_url=page,
                metric_date=date.fromisoformat(day),
                clicks=r.get("clicks"),
                impressions=r.get("impressions"),
                ctr=r.get("ctr"),
                avg_position=r.get("position"),
            )
        )
    return out


def query_rows_to_records(rows: list[dict]) -> list[QueryMetricRecord]:
    """Map GSC rows with keys ['page', 'query', 'date'] to QueryMetricRecords."""
    out: list[QueryMetricRecord] = []
    for r in rows:
        page, query, day = r["keys"][0], r["keys"][1], r["keys"][2]
        out.append(
            QueryMetricRecord(
                raw_url=page,
                query=query,
                metric_date=date.fromisoformat(day),
                clicks=r.get("clicks"),
                impressions=r.get("impressions"),
                ctr=r.get("ctr"),
                avg_position=r.get("position"),
            )
        )
    return out


class GscApiClient:
    def __init__(self, settings: Settings):
        self._s = settings

    def _service(self):
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_file(
            self._s.gsc_service_account_file,
            scopes=["https://www.googleapis.com/auth/webmasters.readonly"],
        )
        return build("searchconsole", "v1", credentials=creds, cache_discovery=False)

    def _query(self, service, body: dict) -> list[dict]:
        rows, start_row = [], 0
        while True:
            body = {**body, "startRow": start_row, "rowLimit": 25000}
            resp = (
                service.searchanalytics()
                .query(siteUrl=self._s.gsc_property, body=body)
                .execute()
            )
            page = resp.get("rows", [])
            rows += page
            if len(page) < 25000:
                break
            start_row += len(page)
        return rows

    async def fetch_page_metrics(self, start: date, end: date) -> list[MetricRecord]:
        service = self._service()
        rows = self._query(
            service,
            {"startDate": start.isoformat(), "endDate": end.isoformat(),
             "dimensions": ["page", "date"]},
        )
        return page_rows_to_records(rows)

    async def fetch_query_metrics(
        self, start: date, end: date, pages: list[str]
    ) -> list[QueryMetricRecord]:
        service = self._service()
        out: list[QueryMetricRecord] = []
        for page_url in pages:
            rows = self._query(
                service,
                {
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "dimensions": ["page", "query", "date"],
                    "dimensionFilterGroups": [
                        {"filters": [{"dimension": "page", "expression": page_url}]}
                    ],
                    "rowLimit": 25000,
                },
            )
            out += query_rows_to_records(rows)
        return out
