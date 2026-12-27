"""Build data/playback.json: where each track starts, and the show's YouTube copy.

    python3 tools/build_playback.py --cues <folder of .cue files> --youtube <csv>

The start times come from the same recordings, read with the same code, as
data/tracklists.json, so the two files line up track by track. A show whose
track count differs is left out rather than guessed. The CSV has three columns:
slug, YouTube video id and the video's length in seconds. A few videos are
shorter than the show, and the length is how the page knows.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))

from djbench.prepare import decode, mixcloud_slug, parse_cue, played, seconds, slugify  # noqa: E402

VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def starts_by_show(cues: Path, tracklists: dict) -> tuple[dict[str, list[int]], list[str]]:
    """Start times per show, and the shows whose recording no longer lines up."""
    found, skipped = {}, []
    for path in sorted(p for p in cues.rglob("*.cue*") if not p.name.startswith("._")):
        text = decode(path.read_bytes())
        slug = mixcloud_slug(text)
        if slug not in tracklists:
            slug = slugify(path.name.split(".cue")[0])
        show = tracklists.get(slug)
        if not show or show["order_from"] != "recording" or slug in found:
            continue
        tracks = played(parse_cue(path.name, text))
        if len(tracks) != len(show["tracks"]):
            skipped.append(slug)
            continue
        found[slug] = [seconds(t.start) for t in tracks]
    return found, [s for s in skipped if s not in found]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cues", type=Path, required=True)
    parser.add_argument("--youtube", type=Path, required=True)
    args = parser.parse_args()

    tracklists = json.loads((ROOT / "data/tracklists.json").read_text("utf-8"))["shows"]
    starts, skipped = starts_by_show(args.cues, tracklists)
    with args.youtube.open(newline="", encoding="utf-8") as fh:
        videos = {row["slug"]: row for row in csv.DictReader(fh)}
    if bad := [v["video"] for v in videos.values() if not VIDEO_ID.match(v["video"])]:
        parser.error(f"not YouTube ids: {bad}")

    shows = {}
    for slug in sorted({*starts, *videos}):
        video = videos.get(slug)
        shows[slug] = {
            "starts": starts.get(slug),
            "youtube": video and video["video"],
            "youtube_seconds": video and int(video["seconds"]),
        }
    data = {
        "updated": date.today().isoformat(),
        "source_note": "Seconds into the show where each track in tracklists.json first comes in, "
        "from Rekordbox's recording log, and the id and length of the show's copy on YouTube.",
        "shows": shows,
    }
    lines = json.dumps(data, indent=1, ensure_ascii=False)
    lines = re.sub(r"\[\s+([\d,\s]+?)\s+\]", lambda m: f"[{' '.join(m[1].split())}]", lines)
    (ROOT / "data/playback.json").write_text(lines + "\n", encoding="utf-8")
    print(f"{len(starts)} shows with start times, {len(videos)} on YouTube")
    if skipped:
        print("Left out, track counts differ:", ", ".join(skipped))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
