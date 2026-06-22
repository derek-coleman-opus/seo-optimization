"""Semrush Analytics API adapter (prod path).

Uses the ``url_organic`` report per URL and aggregates its keyword rows into the
per-URL signals the flagging engine reads (ranked keywords, avg position, est. traffic).
The Semrush MCP exposes the same fields for prototyping; both sit behind
``SemrushClient`` so swapping is a config change.
"""

from __future__ import annotations

from datetime import date

from seo_core.config import Settings
from seo_core.enums import Source
from seo_core.ingestion.records import MetricRecord

SEMRUSH_API = "https://api.semrush.com/"


def parse_semrush_csv(text: str) -> list[dict]:
    """Semrush returns ``;``-separated rows with a header line."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    header = lines[0].split(";")
    return [dict(zip(header, ln.split(";"), strict=False)) for ln in lines[1:]]


def aggregate_url(rows: list[dict]) -> dict:
    """Aggregate keyword rows → per-URL signals."""
    positions, traffic = [], 0.0
    for r in rows:
        try:
            positions.append(float(r.get("Position", r.get("Po", "0"))))
        except ValueError:
            continue
        try:
            traffic += float(r.get("Traffic", r.get("Tr", "0")))
        except ValueError:
            pass
    avg_pos = sum(positions) / len(positions) if positions else None
    return {
        "ranked_keywords": float(len(rows)),
        "avg_kw_position": avg_pos,
        "est_traffic": traffic,
    }


class SemrushApiClient:
    def __init__(self, settings: Settings):
        self._s = settings

    async def fetch_url_metrics(self, urls: list[str], as_of: date) -> list[MetricRecord]:
        import httpx

        out: list[MetricRecord] = []
        async with httpx.AsyncClient(timeout=30) as client:
            for url in urls:
                resp = await client.get(
                    SEMRUSH_API,
                    params={
                        "type": "url_organic",
                        "key": self._s.semrush_api_key,
                        "url": url,
                        "database": self._s.semrush_database,
                        "display_limit": 100,
                        "export_columns": "Ph,Po,Nq,Tr",
                    },
                )
                resp.raise_for_status()
                agg = aggregate_url(parse_semrush_csv(resp.text))
                out.append(
                    MetricRecord(
                        source=Source.SEMRUSH,
                        raw_url=url,
                        metric_date=as_of,
                        ranked_keywords=agg["ranked_keywords"],
                        avg_kw_position=agg["avg_kw_position"],
                        est_traffic=agg["est_traffic"],
                    )
                )
        return out
