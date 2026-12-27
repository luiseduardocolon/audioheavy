"""Optional live fetch from Mixcloud's public read API.

Reads need no token. Any failure returns None so callers fall back to the
local catalog. Mixcloud gives no BPM or key, so those stay empty here.
"""

from __future__ import annotations

import logging
import time

import httpx

from .models import Mix

log = logging.getLogger(__name__)
API = "https://api.mixcloud.com"
CACHE_SECONDS = 600
_cache: dict[str, tuple[float, list[Mix] | None]] = {}


def _normalize(item: dict) -> Mix:
    url = item["url"]
    slug = url.rstrip("/").rsplit("/", 1)[-1].lower()
    created = (item.get("created_time") or "")[:10] or None
    return Mix(
        slug=slug,
        title=item["name"],
        published=created,
        duration_seconds=item.get("audio_length"),
        mixcloud_url=url,
        genres=[t["name"] for t in item.get("tags", []) if t.get("name")],
    )


def fetch_mixes(
    user: str,
    client: httpx.Client | None = None,
    limit: int = 50,
    timeout: float = 5.0,
) -> list[Mix] | None:
    own_client = client is None
    client = client or httpx.Client(timeout=timeout)
    try:
        resp = client.get(f"{API}/{user}/cloudcasts/", params={"limit": limit})
        resp.raise_for_status()
        return [_normalize(item) for item in resp.json().get("data", [])]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        log.warning("Mixcloud fetch failed, using local catalog: %s", exc)
        return None
    finally:
        if own_client:
            client.close()


def fetch_mixes_cached(user: str) -> list[Mix] | None:
    """At most one Mixcloud read per user every 10 minutes, failures included,
    so visitors to the public API can't make it hammer Mixcloud."""
    now = time.monotonic()
    hit = _cache.get(user)
    if hit and now - hit[0] < CACHE_SECONDS:
        return hit[1]
    mixes = fetch_mixes(user)
    _cache[user] = (now, mixes)
    return mixes
