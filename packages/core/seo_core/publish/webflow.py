"""Webflow CMS write-back.

Per the chosen policy, we **stage** changes (PATCH the item, do NOT publish) so a human
publishes in Webflow. Existing body content is preserved — the AEO block is appended,
never overwritten. ``render_aeo_html`` and ``build_field_data`` are pure/testable; the
writer adds the GET+PATCH. A fixture writer lets the flow run offline and in tests.
"""

from __future__ import annotations

import html

from seo_core.config import Settings

WEBFLOW_API = "https://api.webflow.com/v2"


def render_aeo_html(aeo: dict | None) -> str:
    """Render the AEO blocks (key takeaways, FAQ, data points) into an HTML fragment."""
    if not aeo:
        return ""
    parts: list[str] = []
    takeaways = aeo.get("key_takeaways") or []
    if takeaways:
        items = "".join(f"<li>{html.escape(t)}</li>" for t in takeaways)
        parts.append(f"<h2>Key takeaways</h2><ul>{items}</ul>")
    faqs = aeo.get("faqs") or []
    if faqs:
        blocks = "".join(
            f"<h3>{html.escape(f.get('question', ''))}</h3>"
            f"<p>{html.escape(f.get('answer', ''))}</p>"
            for f in faqs
        )
        parts.append(f"<h2>Frequently asked questions</h2>{blocks}")
    data_points = aeo.get("data_points") or []
    if data_points:
        items = []
        for d in data_points:
            claim = html.escape(d.get("claim", ""))
            src = d.get("source_url")
            cite = f' (<a href="{html.escape(src)}">source</a>)' if src else ""
            items.append(f"<li>{claim}{cite}</li>")
        parts.append(f"<h2>By the numbers</h2><ul>{''.join(items)}</ul>")
    if not parts:
        return ""
    return '<section data-source="opus-seo-optimizer">' + "".join(parts) + "</section>"


def build_field_data(
    field_map: dict[str, str],
    *,
    title: str | None,
    meta: str | None,
    aeo: dict | None,
    current_field_data: dict | None,
) -> dict:
    """Build the Webflow ``fieldData`` patch: title + meta + (existing body + AEO block)."""
    current = current_field_data or {}
    field_data: dict = {}
    if title and field_map.get("title"):
        field_data[field_map["title"]] = title
    if meta and field_map.get("meta"):
        field_data[field_map["meta"]] = meta
    body_field = field_map.get("body")
    aeo_html = render_aeo_html(aeo)
    if body_field and aeo_html:
        existing = current.get(body_field) or ""
        # Idempotency: don't append our block twice.
        if 'data-source="opus-seo-optimizer"' in existing:
            field_data[body_field] = existing
        else:
            field_data[body_field] = existing + aeo_html
    return field_data


class WebflowApiWriter:
    name = "webflow"

    def __init__(self, settings: Settings):
        self._token = settings.webflow_api_token

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token}", "accept": "application/json"}

    async def get_item(self, collection_id: str, item_id: str) -> dict:
        import httpx

        async with httpx.AsyncClient(timeout=30, headers=self._headers()) as client:
            resp = await client.get(f"{WEBFLOW_API}/collections/{collection_id}/items/{item_id}")
            resp.raise_for_status()
            return resp.json().get("fieldData", {})

    async def update_item(self, collection_id: str, item_id: str, field_data: dict) -> dict:
        """PATCH the item (staged). Deliberately NOT the /live endpoint — no publish."""
        import httpx

        async with httpx.AsyncClient(timeout=30, headers=self._headers()) as client:
            resp = await client.patch(
                f"{WEBFLOW_API}/collections/{collection_id}/items/{item_id}",
                json={"fieldData": field_data},
            )
            resp.raise_for_status()
            return resp.json()


class FixtureWebflowWriter:
    """Offline writer: returns a stub current item and echoes the staged patch."""

    name = "fixture-webflow"

    async def get_item(self, collection_id: str, item_id: str) -> dict:
        return {"post-body": "<p>Existing page content.</p>"}

    async def update_item(self, collection_id: str, item_id: str, field_data: dict) -> dict:
        return {"staged": True, "fieldData": field_data}


def build_webflow_writer(settings: Settings):
    if settings.webflow_api_token:
        return WebflowApiWriter(settings)
    return FixtureWebflowWriter()
