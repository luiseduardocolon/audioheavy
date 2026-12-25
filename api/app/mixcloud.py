"""Optional live fetch from Mixcloud's public read API.

Reads need no token. Any failure returns None so callers fall back to the
local catalog. Mixcloud gives no BPM or key, so those stay empty here.
"""

from __future__ import annotations

import logging

import httpx

from .models import Mix

log = logging.getLogger(__name__)
API = "https://api.mixcloud.com"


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
