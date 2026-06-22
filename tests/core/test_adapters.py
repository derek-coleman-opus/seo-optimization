"""Pure parser tests for each source adapter (offline, no network)."""

from datetime import date

from seo_core.enums import PageType, Source
from seo_core.ingestion.ga4 import report_to_records
from seo_core.ingestion.gsc import page_rows_to_records, query_rows_to_records
from seo_core.ingestion.semrush_api import aggregate_url, parse_semrush_csv
from seo_core.ingestion.webflow import items_to_records


def test_webflow_items_to_records_builds_url_from_route():
    items = [
        {
            "id": "abc123",
            "lastPublished": "2026-01-10T00:00:00Z",
            "lastUpdated": "2026-03-01T00:00:00Z",
            "fieldData": {"slug": "ai-video-editor", "name": "AI Video Editor"},
        }
    ]
    [rec] = items_to_records("col1", items, "/blog/{slug}", "https://opus.pro", PageType.CMS_BLOG)
    assert rec.raw_url == "https://opus.pro/blog/ai-video-editor"
    assert rec.title == "AI Video Editor"
    assert rec.webflow_item_id == "abc123"
    assert rec.last_updated_at.year == 2026


def test_gsc_page_rows_to_records():
    rows = [{"keys": ["https://opus.pro/blog/x", "2026-06-01"], "clicks": 12, "position": 4.5}]
    [rec] = page_rows_to_records(rows)
    assert rec.source is Source.GSC
    assert rec.raw_url == "https://opus.pro/blog/x"
    assert rec.metric_date == date(2026, 6, 1)
    assert rec.avg_position == 4.5


def test_gsc_query_rows_to_records():
    rows = [{"keys": ["https://opus.pro/x", "ai editor", "2026-06-01"], "impressions": 100}]
    [rec] = query_rows_to_records(rows)
    assert rec.query == "ai editor"
    assert rec.impressions == 100


def test_ga4_report_to_records_parses_compact_date():
    rows = [{"path": "/blog/x", "date": "20260601", "sessions": 30.0, "conversions": 2.0}]
    [rec] = report_to_records(rows)
    assert rec.source is Source.GA4
    assert rec.raw_url == "/blog/x"  # bare path; normalize() prepends origin later
    assert rec.metric_date == date(2026, 6, 1)
    assert rec.sessions == 30.0


def test_semrush_parse_and_aggregate():
    text = "Ph;Po;Nq;Tr\nai video editor;5;1000;120.5\nvideo clipper;12;500;30.0"
    rows = parse_semrush_csv(text)
    assert len(rows) == 2
    agg = aggregate_url(rows)
    assert agg["ranked_keywords"] == 2.0
    assert agg["avg_kw_position"] == (5 + 12) / 2
    assert agg["est_traffic"] == 150.5
