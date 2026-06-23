"""Fetch and parse live page content (title / meta / h1 / body / word count).

``parse_html`` is pure and unit-tested; ``fetch_content`` adds the network call.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PageContent:
    title: str | None
    meta_description: str | None
    h1: str | None
    headings: list[str]
    body_text: str
    word_count: int


def parse_html(html: str) -> PageContent:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    title = soup.title.string.strip() if soup.title and soup.title.string else None
    meta_el = soup.find("meta", attrs={"name": "description"})
    meta = meta_el.get("content", "").strip() if meta_el else None
    h1_el = soup.find("h1")
    h1 = h1_el.get_text(strip=True) if h1_el else None
    headings = [
        h.get_text(strip=True) for h in soup.find_all(["h2", "h3"]) if h.get_text(strip=True)
    ]
    body = " ".join(soup.get_text(separator=" ").split())
    return PageContent(
        title=title,
        meta_description=meta,
        h1=h1,
        headings=headings,
        body_text=body,
        word_count=len(body.split()),
    )


def truncate_words(text: str, max_words: int) -> str:
    words = text.split()
    return text if len(words) <= max_words else " ".join(words[:max_words]) + " …"


async def fetch_content(url: str, timeout: float = 20.0) -> PageContent:
    import httpx

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        resp = await client.get(url, headers={"User-Agent": "opus-seo-optimizer/0.1"})
        resp.raise_for_status()
        return parse_html(resp.text)
