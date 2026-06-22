"""Cross-source URL canonicalization.

Every source reports URLs differently:

* **GSC** → full URLs, sometimes with ``www`` and ``utm_*`` params.
* **GA4** → bare paths (``/blog/foo``), no host.
* **Semrush** → full URLs with protocol / trailing-slash variants.
* **Webflow** → slugs that the adapter expands into a live URL.

This module reduces any of them to a single canonical form so metrics from
different sources land on the same page. It is a **pure** module: no config, no
DB, no network — which is exactly what makes it exhaustively unit-testable, and
why it is the first thing to build (a wrong join silently corrupts every decay
calculation downstream).

Canonicalization rules (in order):

1. Force ``https``; lowercase host; strip a leading ``www.``.
2. Map any *parked* host (and the empty host of a path-only input) to the
   production host.
3. Preserve path **case** (paths can be case-sensitive), but collapse duplicate
   slashes and strip a trailing slash (except root).
4. Drop the fragment and every query param except an explicit allowlist
   (``keep_params``); dropped params are returned for auditing.
5. Percent-decode unreserved characters; upper-case the hex of everything else.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit

_PCT = re.compile(r"%([0-9A-Fa-f]{2})")
_MULTISLASH = re.compile(r"/{2,}")


@dataclass(frozen=True)
class NormalizedUrl:
    """Result of :func:`normalize_url`.

    * ``canonical_url`` — the join key for GSC / Semrush / Webflow (e.g.
      ``https://opus.pro/blog/foo``).
    * ``path`` — the join key for GA4, which is path-keyed (e.g. ``/blog/foo``).
    * ``foreign_host`` — ``True`` if the host was neither the production host nor
      a parked alias; such URLs will not match a page and should surface in the
      "unmatched URLs" admin view rather than be silently dropped.
    """

    canonical_url: str
    path: str
    host: str
    dropped_params: tuple[tuple[str, str], ...]
    foreign_host: bool


def _decode_unreserved(s: str) -> str:
    """Decode ``%XX`` for unreserved chars only; normalize remaining hex to upper.

    Decoding *only* unreserved characters avoids changing path semantics (e.g.
    never turning ``%2F`` into a real ``/``).
    """

    def repl(m: re.Match[str]) -> str:
        ch = chr(int(m.group(1), 16))
        if ch.isalnum() or ch in "-._~":
            return ch
        return "%" + m.group(1).upper()

    return _PCT.sub(repl, s)


def _normalize_path(path: str) -> str:
    if not path:
        return "/"
    path = _decode_unreserved(path)
    path = _MULTISLASH.sub("/", path)
    if not path.startswith("/"):
        path = "/" + path
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path or "/"


def _strip_www(host: str) -> str:
    return host[4:] if host.startswith("www.") else host


def normalize_url(
    raw: str,
    *,
    site_origin: str,
    parked_hosts: frozenset[str] | set[str] = frozenset(),
    keep_params: frozenset[str] | set[str] | tuple[str, ...] = (),
) -> NormalizedUrl:
    """Canonicalize ``raw`` (a full URL or a bare path) against ``site_origin``."""
    raw = (raw or "").strip()
    site_host = _strip_www(urlsplit(site_origin).netloc.lower())
    parked = {_strip_www(h.lower()) for h in parked_hosts}
    keep = set(keep_params)

    parts = urlsplit(raw)

    if not parts.netloc and not parts.scheme:
        # Path-only input (typically GA4 pagePath).
        host = site_host
        foreign = False
        path = _normalize_path(parts.path)
    else:
        netloc = parts.netloc.split("@")[-1].split(":")[0]  # drop userinfo + port
        host = _strip_www(netloc.lower())
        if not host or host in parked:
            host = site_host
        foreign = host != site_host
        path = _normalize_path(parts.path)

    kept: list[tuple[str, str]] = []
    dropped: list[tuple[str, str]] = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        (kept if key in keep else dropped).append((key, value))
    kept.sort()

    canonical = f"https://{host}{path}"
    if kept:
        canonical = f"{canonical}?{urlencode(kept)}"

    return NormalizedUrl(
        canonical_url=canonical,
        path=path,
        host=host,
        dropped_params=tuple(dropped),
        foreign_host=foreign,
    )
