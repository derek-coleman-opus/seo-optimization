"""GA4 Data API adapter — sessions / engaged sessions / conversions by page path."""

from __future__ import annotations

from datetime import date, datetime

from seo_core.config import Settings
from seo_core.enums import Source
from seo_core.ingestion.records import MetricRecord


def report_to_records(rows: list[dict]) -> list[MetricRecord]:
    """Map GA4 report rows (dims [pagePath, date], metrics [sessions, engaged, conv]).

    ``rows`` is a normalized list of ``{"path", "date", "sessions", ...}`` so this stays
    SDK-shape-agnostic and unit-testable.
    """
    out: list[MetricRecord] = []
    for r in rows:
        out.append(
            MetricRecord(
                source=Source.GA4,
                raw_url=r["path"],  # bare path; normalize() prepends the origin
                metric_date=datetime.strptime(r["date"], "%Y%m%d").date(),
                sessions=r.get("sessions"),
                engaged_sessions=r.get("engaged_sessions"),
                conversions=r.get("conversions"),
            )
        )
    return out


class Ga4ApiClient:
    def __init__(self, settings: Settings):
        self._s = settings

    async def fetch_page_metrics(self, start: date, end: date) -> list[MetricRecord]:
        from google.analytics.data_v1beta import BetaAnalyticsDataClient
        from google.analytics.data_v1beta.types import (
            DateRange,
            Dimension,
            Metric,
            RunReportRequest,
        )
        from google.oauth2 import service_account

        creds = service_account.Credentials.from_service_account_file(
            self._s.ga4_service_account_file,
            scopes=["https://www.googleapis.com/auth/analytics.readonly"],
        )
        client = BetaAnalyticsDataClient(credentials=creds)

        rows: list[dict] = []
        offset = 0
        while True:
            request = RunReportRequest(
                property=f"properties/{self._s.ga4_property_id}",
                dimensions=[Dimension(name="pagePath"), Dimension(name="date")],
                metrics=[
                    Metric(name="sessions"),
                    Metric(name="engagedSessions"),
                    Metric(name="conversions"),
                ],
                date_ranges=[DateRange(start_date=start.isoformat(), end_date=end.isoformat())],
                limit=100000,
                offset=offset,
            )
            resp = client.run_report(request)
            for row in resp.rows:
                rows.append(
                    {
                        "path": row.dimension_values[0].value,
                        "date": row.dimension_values[1].value,
                        "sessions": float(row.metric_values[0].value),
                        "engaged_sessions": float(row.metric_values[1].value),
                        "conversions": float(row.metric_values[2].value),
                    }
                )
            offset += len(resp.rows)
            if offset >= resp.row_count or not resp.rows:
                break
        return report_to_records(rows)
