"""Source-agnostic ingestion records produced by adapters and consumed by upserts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from seo_core.enums import PageType, Source


@dataclass
class PageRecord:
    """A page/CMS item from Webflow (or another inventory source)."""

    raw_url: str
    page_type: PageType = PageType.STATIC
    title: str | None = None
    published_at: datetime | None = None
    last_updated_at: datetime | None = None
    webflow_collection_id: str | None = None
    webflow_item_id: str | None = None


@dataclass
class MetricRecord:
    """A per-(url, day) metric row from any source. Unused fields stay ``None``."""

    source: Source
    raw_url: str
    metric_date: date
    # GSC
    clicks: float | None = None
    impressions: float | None = None
    ctr: float | None = None
    avg_position: float | None = None
    # GA4
    sessions: float | None = None
    engaged_sessions: float | None = None
    conversions: float | None = None
    # Semrush
    est_traffic: float | None = None
    ranked_keywords: float | None = None
    avg_kw_position: float | None = None


@dataclass
class QueryMetricRecord:
    """A GSC per-(url, query, day) metric row."""

    raw_url: str
    query: str
    metric_date: date
    clicks: float | None = None
    impressions: float | None = None
    ctr: float | None = None
    avg_position: float | None = None
