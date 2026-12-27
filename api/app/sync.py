"""Weekly Mixcloud sync.

Reads the public Mixcloud API (no token), then:
  - adds shows that data/mixes.json does not have yet, and fills in a missing
    publish date or length on the ones it does. It never overwrites a value.
  - reads a track list out of a new show's description into data/tracklists.json,
    and fills missing BPM, keys and energy from that file.
  - appends one row per show, and one profile row, to data/metrics.csv.

Run from api/:  uv run python -m app.sync [--dry-run]
The GitHub Action turns the result into a pull request; nothing lands on main
without a review.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

import httpx

from .mixcloud import API
from .models import Catalog
from .tracklists import parse_description

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "data" / "mixes.json"
TRACKLISTS = ROOT / "data" / "tracklists.json"
METRICS = ROOT / "data" / "metrics.csv"
METRIC_FIELDS = ["date", "slug", "plays", "favorites", "reposts", "listeners", "followers"]
PROFILE_SLUG = "_profile"
MAX_PAGES = 20
MAX_WAIT_SECONDS = 120


class SyncError(RuntimeError):
    """The sync could not read a complete picture, so it writes nothing."""


def _get(client: httpx.Client, url: str, params: dict | None = None, sleep=time.sleep) -> dict:
    """GET JSON. On a rate limit, wait as long as Mixcloud asks, once."""
    for attempt in range(2):
        resp = client.get(url, params=params)
        limited = resp.status_code in (403, 429) and "retry-after" in resp.headers
        if limited and attempt == 0:
            try:
                wait = int(resp.headers["retry-after"])
            except ValueError as exc:
                raise SyncError("unreadable Retry-After header") from exc
            if wait > MAX_WAIT_SECONDS:
                raise SyncError(f"rate limited for {wait}s; try again on the next run")
            sleep(wait)
            continue
        resp.raise_for_status()
        return resp.json()
    raise SyncError("still rate limited after waiting")


def _is_api_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.netloc == urlsplit(API).netloc


def fetch_all(client: httpx.Client, user: str) -> tuple[dict, list[dict]]:
    """Return the profile and every public show, following the paging links."""
    profile = _get(client, f"{API}/{user}/")
    shows: list[dict] = []
    url, params = f"{API}/{user}/cloudcasts/", {"limit": 100}
    for _ in range(MAX_PAGES):
        page = _get(client, url, params)
        shows.extend(page["data"])
        url, params = page.get("paging", {}).get("next"), None
        if not url:
            break
        if not _is_api_url(url):
            raise SyncError("paging link leaves the Mixcloud API")
    else:
        raise SyncError(f"more than {MAX_PAGES} pages; raise MAX_PAGES if that is real")
    if not shows:
        raise SyncError("Mixcloud returned no shows")
    return profile, shows


def slug_of(show: dict) -> str:
    """Catalog slug: lowercase, with anything outside a-z, 0-9 and - made a hyphen."""
    raw = show["url"].rstrip("/").rsplit("/", 1)[-1].lower()
    return re.sub(r"[^a-z0-9]+", "-", raw).strip("-")


def episode_of(title: str) -> int | None:
    match = re.search(r"\bepisode\s+(\d+)\b", title, re.IGNORECASE)
    return int(match[1]) if match else None


def new_entry(show: dict) -> dict:
    """A catalog record. BPM, keys and energy stay empty: Mixcloud has none."""
    genres = [t["name"].strip().lower() for t in show.get("tags", []) if t.get("name", "").strip()]
    return {
        "slug": slug_of(show),
        "title": show["name"],
        "episode": episode_of(show["name"]),
        "published": (show.get("created_time") or "")[:10] or None,
        "duration_seconds": show.get("audio_length"),
        "mixcloud_url": show["url"],
        "youtube_url": None,
        "genres": genres or ["untagged"],
        "bpm_min": None,
        "bpm_max": None,
        "camelot_keys": [],
        "energy": None,
        "featured": False,
    }


def merge(catalog: dict, shows: list[dict], today: date) -> tuple[dict, list[str], list[str]]:
    """Add missing shows and fill gaps. Returns (catalog, added, filled)."""
    known = {m["mixcloud_url"].lower(): m for m in catalog["mixes"]}
    slugs = {m["slug"] for m in catalog["mixes"]}
    added, filled = [], []
    for show in shows:
        entry = new_entry(show)
        current = known.get(show["url"].lower())
        if current is None:
            if entry["slug"] in slugs:
                raise SyncError(f"two shows share the slug {entry['slug']}")
            slugs.add(entry["slug"])
            catalog["mixes"].append(entry)
            added.append(entry["slug"])
            continue
        gaps = [f for f in ("published", "duration_seconds") if current.get(f) is None]
        gaps = [f for f in gaps if entry[f] is not None]
        for field in gaps:
            current[field] = entry[field]
        if gaps:
            filled.append(current["slug"])
    if added or filled:
        # Newest first; undated shows keep their relative order at the end.
        catalog["mixes"].sort(key=lambda m: m["published"] or "", reverse=True)
        catalog["updated"] = today.isoformat()
    Catalog.model_validate(catalog)
    return catalog, added, filled


def add_tracklists(tracklists: dict, client: httpx.Client, shows: list[dict]) -> list[str]:
    """Read the description of every show that has no track list yet."""
    added = []
    for show in shows:
        slug = slug_of(show)
        if slug in tracklists["shows"]:
            continue
        url = API + show["key"]
        if not _is_api_url(url):
            raise SyncError("show key leaves the Mixcloud API")
        if names := parse_description(_get(client, url).get("description") or ""):
            blank = {"key": None, "bpm": None, "seconds": None, "energy": None}
            tracks = [{"name": name, **blank} for name in names]
            tracklists["shows"][slug] = {"order_from": "mixcloud", "tracks": tracks}
            added.append(slug)
    return added


def summarize(tracks: list[dict]) -> dict:
    """A show's BPM range, keys and typical energy, if most tracks have them."""
    known = [t for t in tracks if t["bpm"] and t["key"]]
    if len(known) < len(tracks) / 2:
        return {}
    middle = median(t["bpm"] for t in known)
    # A 62 BPM track in a 124 BPM set is the same tempo counted by halves.
    tempos = [
        min((t["bpm"] * f for f in (0.5, 1, 2)), key=lambda b: abs(b - middle)) for t in known
    ]
    keys = sorted({t["key"] for t in known}, key=lambda k: (int(k[:-1]), k[-1]))
    energies = [t["energy"] for t in known if t["energy"]]
    return {
        "bpm_min": round(min(tempos)),
        "bpm_max": round(max(tempos)),
        "camelot_keys": keys,
        "energy": round(median(energies)) if energies else None,
    }


def fill_music(catalog: dict, tracklists: dict) -> list[str]:
    """Fill empty BPM, keys and energy. A value already there stays."""
    filled = []
    for mix in catalog["mixes"]:
        show = tracklists["shows"].get(mix["slug"])
        values = summarize(show["tracks"]) if show else {}
        if gaps := {k: v for k, v in values.items() if v and not mix.get(k)}:
            mix.update(gaps)
            filled.append(mix["slug"])
    return filled


def metric_rows(profile: dict, shows: list[dict], today: date) -> list[dict]:
    """Missing counts stay blank, never zero: a hidden stat is not a zero."""
    day = today.isoformat()
    rows = [{"date": day, "slug": PROFILE_SLUG, "followers": profile.get("follower_count")}]
    for show in shows:
        rows.append(
            {
                "date": day,
                "slug": slug_of(show),
                "plays": show.get("play_count"),
                "favorites": show.get("favorite_count"),
                "reposts": show.get("repost_count"),
                "listeners": show.get("listener_count"),
            }
        )
    return rows


def write_metrics(path: Path, rows: list[dict]) -> None:
    """Append today's rows. A second run on one day replaces that day's rows."""
    day = rows[0]["date"]
    kept: list[dict] = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as fh:
            kept = [r for r in csv.DictReader(fh) if r["date"] != day]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, METRIC_FIELDS, restval="", lineterminator="\n")
        writer.writeheader()
        writer.writerows(kept + rows)


def summary(added: list[str], filled: list[str], listed: list[str], shows: list[dict]) -> str:
    counted = [s["play_count"] for s in shows if s.get("play_count") is not None]
    plays = f"{sum(counted):,} plays" if counted else "no public play counts"
    return (
        f"{len(shows)} shows on Mixcloud, {plays}. "
        f"{len(added)} added to the catalog, {len(filled)} had a gap filled, "
        f"{len(listed)} new track lists."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--user", default="audioheavymusic")
    parser.add_argument("--dry-run", action="store_true", help="report, write nothing")
    args = parser.parse_args(argv)
    today = datetime.now(UTC).date()
    try:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        tracklists = json.loads(TRACKLISTS.read_text(encoding="utf-8"))
        with httpx.Client(timeout=20.0) as client:
            profile, shows = fetch_all(client, args.user)
            listed = add_tracklists(tracklists, client, shows)
        catalog, added, filled = merge(catalog, shows, today)
        filled = sorted({*filled, *fill_music(catalog, tracklists)} - {*added})
        Catalog.model_validate(catalog)
    except (SyncError, httpx.HTTPError, KeyError, ValueError) as exc:
        print(f"Sync stopped, nothing written: {exc}", file=sys.stderr)
        return 1
    if not args.dry_run:
        if added or filled:
            catalog["updated"] = today.isoformat()
            text = json.dumps(catalog, indent=2, ensure_ascii=False) + "\n"
            CATALOG.write_text(text, encoding="utf-8")
        if listed:
            tracklists["updated"] = today.isoformat()
            text = json.dumps(tracklists, indent=1, ensure_ascii=False) + "\n"
            TRACKLISTS.write_text(text, encoding="utf-8")
        write_metrics(METRICS, metric_rows(profile, shows, today))
    print(summary(added, filled, listed, shows))
    if args.dry_run:
        for label, slugs in (
            ("Would add", added),
            ("Would fill a gap in", filled),
            ("Would add a track list to", listed),
        ):
            print(f"{label}: {', '.join(slugs) or 'nothing'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
