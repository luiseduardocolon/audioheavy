"""Build data/tracklists.json from a DJ's own files.

Inputs: the .cue files Rekordbox saves with each recording, the track lists
written in Mixcloud descriptions, and a Rekordbox XML export for the numbers.

The public file holds published shows only. Names come from the Mixcloud list,
or from the file's tags tidied to the same style. File paths, comments and
unpublished sets stay in a private folder that Git ignores.
"""

from __future__ import annotations

import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

from . import names


@dataclass
class CueTrack:
    title: str = ""
    artist: str = ""
    file: str = ""
    start: str = ""
    brief: bool = False


@dataclass
class Cue:
    name: str
    title: str = ""
    date: str = ""
    tracks: list[CueTrack] = field(default_factory=list)


def decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def parse_cue(name: str, text: str) -> Cue:
    cue = Cue(name)
    for line in text.splitlines():
        word, _, rest = line.strip().partition(" ")
        word, rest = word.upper(), rest.strip()
        quoted = re.match(r'"(.*)"', rest)
        value = quoted[1] if quoted else rest
        if word == "TRACK":
            cue.tracks.append(CueTrack())
        elif word == "REM" and rest.upper().startswith("DATE "):
            cue.date = rest[5:].strip()
        elif cue.tracks:
            track = cue.tracks[-1]
            if word == "TITLE":
                track.title = value
            elif word == "PERFORMER":
                track.artist = value
            elif word == "FILE":
                track.file = value
            elif word == "INDEX" and rest.startswith("01 "):
                track.start = rest[3:].strip()
        elif word == "TITLE":
            cue.title = value
    return cue


def normal(text: str) -> str:
    """Letters and digits only, no accents: 'Olé (Remix)' and 'ole remix' agree."""
    plain = (
        unicodedata.normalize("NFKD", re.sub("['\u2019`]", "", text))
        .encode("ascii", "ignore")
        .decode()
    )
    return re.sub(r"[^a-z0-9]+", " ", plain.lower()).strip()


def stem(path: str) -> str:
    return normal(re.sub(r"\.\w{2,4}$", "", unquote(path).replace("\\", "/").rsplit("/", 1)[-1]))


COMMON = frozenset(
    "a and edit extended feat ft mix original pn remix the version vs with x".split()
)
MIN_LIKENESS = 0.6


class Library:
    """A Rekordbox XML export, searchable by file name, then by artist and title."""

    def __init__(self, path: Path):
        self.by_file, self.by_name, self.by_title = (defaultdict(list) for _ in range(3))
        for item in ET.parse(path).getroot().find("COLLECTION"):
            title, artist = normal(item.get("Name", "")), normal(item.get("Artist", ""))
            self.by_file[stem(item.get("Location", ""))].append(item)
            self.by_name[artist, title].append(item)
            self.by_title[title].append(item)

        self.words = [
            (item, frozenset(normal(f"{item.get('Name')} {item.get('Artist')}").split()) - COMMON)
            for item in ET.parse(path).getroot().find("COLLECTION")
        ]
        counts = Counter(word for _, words in self.words for word in words)
        self.weight = {w: math.log(1 + len(self.words) / n) for w, n in counts.items()}

    def _sum(self, words: frozenset[str]) -> float:
        rare = math.log(1 + len(self.words))
        return sum(self.weight.get(w, rare) for w in words)

    def search(self, name: str) -> tuple[ET.Element | None, str]:
        """Match a name typed by hand, such as "Rebirth - Tinlicker ft Hero Baldwin".

        Rare words count for more. Both names must cover most of each other, and
        two versions that fit about equally but differ on key are no match.
        """
        wanted = frozenset(normal(name).split()) - COMMON
        scored = []
        for item, words in self.words:
            if shared := wanted & words:
                both = self._sum(shared)
                scored.append((both / self._sum(wanted | words), item))
        if not scored:
            return None, "missing"
        best = max(score for score, _ in scored)
        if best < MIN_LIKENESS:
            return None, "missing"
        close = [item for score, item in scored if score >= best - 0.05]
        values = {(i.get("Tonality"), round(float(i.get("AverageBpm") or 0))) for i in close}
        return (close[0], "words") if len(values) == 1 else (None, "ambiguous")

    def find(self, track: CueTrack) -> tuple[ET.Element | None, str]:
        """The match and how it was made. Copies that disagree on key are no match."""
        title, artist = normal(track.title), normal(track.artist)
        tries = [
            ("file", self.by_file.get(stem(track.file), []) if track.file else []),
            ("name", self.by_name.get((artist, title), []) if title else []),
            ("title", self.by_title.get(title, []) if title else []),
        ]
        ambiguous = False
        for how, items in tries:
            values = {(i.get("Tonality"), i.get("AverageBpm")) for i in items}
            if len(values) == 1:
                return items[0], how
            ambiguous |= len(values) > 1
        return None, "ambiguous" if ambiguous else "missing"


def energy(comment: str) -> int | None:
    """Mixed In Key's 1 to 10, from "8A - Energy 6" or "08A - 126 - 6"."""
    found = re.match(r"\d{1,2}[AB] - (?:Energy (\d+)|[\d.]+ - (\d+)$)", comment)
    value = int(found[1] or found[2]) if found else 0
    return value if 1 <= value <= 10 else None


def track_data(item: ET.Element | None) -> dict:
    if item is None:
        return {"key": None, "bpm": None, "seconds": None, "energy": None}
    bpm = float(item.get("AverageBpm") or 0)
    return {
        "key": item.get("Tonality") or None,
        "bpm": round(bpm, 1) or None,
        "seconds": int(item.get("TotalTime") or 0) or None,
        "energy": energy(item.get("Comments") or ""),
    }


MIN_SHOWN = 20  # seconds; anything shorter was loaded, not played
MIN_ON_AIR = 45  # seconds; a shorter song is listed, marked brief, and not scored
MIN_TRACKS = 5


def seconds(start: str) -> int:
    hours, minutes, rest = (int(part) for part in start.split(":"))
    return hours * 3600 + minutes * 60 + rest


def played(cue: Cue) -> list[CueTrack]:
    """The set in order. While two tracks blend, Rekordbox logs them back and
    forth (A B A B), so a track counts once, where it first came in."""
    starts = [seconds(t.start) for t in cue.tracks]
    first: dict[tuple[str, str], CueTrack] = {}
    on_air: dict[tuple[str, str], int] = defaultdict(int)
    for i, track in enumerate(cue.tracks):
        name = normal(track.artist), normal(track.title)
        first.setdefault(name, track)
        last = i + 1 == len(starts)
        on_air[name] += MIN_ON_AIR if last else starts[i + 1] - starts[i]
    for name, track in first.items():
        track.brief = on_air[name] < MIN_ON_AIR
    return [track for name, track in first.items() if on_air[name] >= MIN_SHOWN]


LINK = re.compile(r"^REM SHARED_URL\d* https://www\.mixcloud\.com/[^/\s]+/([^/\s]+)", re.MULTILINE)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def mixcloud_slug(text: str) -> str | None:
    """The show a recording was published as, from the link Rekordbox saved."""
    found = LINK.search(text)
    return slugify(found[1]) if found else None


def recorded(
    cues: Path, library: Library, published: set[str], corrections: dict[str, str] | None = None
) -> tuple[dict, list[dict]]:
    """Published shows with a usable recording, and a private report on every file."""
    shows, report = {}, []
    for path in sorted(p for p in cues.rglob("*") if p.is_file() and ".cue" in p.name):
        if path.name.startswith("._"):
            continue
        text = decode(path.read_bytes())
        slug = mixcloud_slug(text)
        if slug not in published:  # a renamed show: Mixcloud's default is the file name
            slug = slugify(path.name.split(".cue")[0])
        tracks = played(parse_cue(path.name, text))
        found = [library.find(t) for t in tracks]
        rows = [
            {
                "name": (corrections or {}).get(names.key(t.title, t.artist))
                or names.clean(t.title, t.artist)
                or None,
                **track_data(item),
                **({"brief": True} if t.brief else {}),
            }
            for t, (item, _) in zip(tracks, found, strict=True)
        ]
        used = slug in published and slug not in shows and len(tracks) >= MIN_TRACKS
        if used:
            shows[slug] = {"order_from": "recording", "tracks": rows}
        private = [
            {**row, "title": t.title, "artist": t.artist, "match": how}
            for t, (_, how), row in zip(tracks, found, rows, strict=True)
        ]
        report.append({"file": path.name, "show": slug, "used": used, "tracks": private})
    return shows, report


def described(lists: dict[str, list[str]], library: Library) -> dict:
    """Shows whose Mixcloud description is a track list, with those names."""
    return {
        slug: {
            "order_from": "mixcloud",
            "tracks": [{"name": n, **track_data(library.search(n)[0])} for n in listed],
        }
        for slug, listed in lists.items()
    }
