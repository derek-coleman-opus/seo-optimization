"""Webflow CMS v2 adapter — page inventory + publish/last-updated dates.

``items_to_records`` is a pure function (tested against recorded JSON); the client is
a thin async ``httpx`` wrapper around it.
"""

from __future__ import annotations

from datetime import datetime

from seo_core.config import Settings
from seo_core.enums import PageType
from seo_core.ingestion.records import PageRecord

WEBFLOW_API = "https://api.webflow.com/v2"


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def items_to_records(
    collection_id: str, items: list[dict], route_template: str, origin: str, page_type: PageType
) -> list[PageRecord]:
    """Map raw Webflow CMS items to :class:`PageRecord`s using the collection's URL route."""
    records: list[PageRecord] = []
    for it in items:
        field_data = it.get("fieldData", {})
        slug = field_data.get("slug")
        if not slug:
            continue
        path = route_template.format(slug=slug)
        records.append(
            PageRecord(
                raw_url=origin.rstrip("/") + path,
                page_type=page_type,
                title=field_data.get("name"),
                published_at=_parse_dt(it.get("lastPublished") or it.get("createdOn")),
                last_updated_at=_parse_dt(it.get("lastUpdated") or it.get("lastPublished")),
                webflow_collection_id=collection_id,
                webflow_item_id=it.get("id"),
            )
        )
    return records


class WebflowApiClient:
    """Real Webflow client. Iterates the configured collections and their items."""

    def __init__(self, settings: Settings):
        self._s = settings
        self._token = settings.webflow_api_token
        self._routes = settings.webflow_collection_routes  # {collection_id: "/blog/{slug}"}

    async def list_pages(self) -> list[PageRecord]:
        import httpx

        headers = {"Authorization": f"Bearer {self._token}", "accept": "application/json"}
        records: list[PageRecord] = []
        async with httpx.AsyncClient(timeout=30, headers=headers) as client:
            for collection_id, route in self._routes.items():
                offset = 0
                while True:
                    resp = await client.get(
                        f"{WEBFLOW_API}/collections/{collection_id}/items",
                        params={"limit": 100, "offset": offset},
                    )
                    resp.raise_for_status()
                    body = resp.json()
                    items = body.get("items", [])
                    records += items_to_records(
                        collection_id, items, route, self._s.seo_site_origin, PageType.CMS_BLOG
                    )
                    total = body.get("pagination", {}).get("total", 0)
                    offset += len(items)
                    if not items or offset >= total:
                        break
        return records
