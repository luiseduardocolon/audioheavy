"""Tracks, Camelot keys and transitions."""

from __future__ import annotations

import re
from dataclasses import dataclass

CAMELOT = re.compile(r"^(1[0-2]|[1-9])([AB])$")


@dataclass(frozen=True)
class Track:
    """One track as a model sees it. The id says nothing about its position."""

    id: str
    key: str | None
    bpm: float | None
    seconds: int | None = None
    energy: int | None = None


def parse_key(key: str | None) -> tuple[int, str] | None:
    match = CAMELOT.match((key or "").strip().upper())
    return (int(match[1]), match[2]) if match else None


def key_distance(a: str | None, b: str | None) -> int | None:
    """Steps on the Camelot wheel, plus one for switching between A and B."""
    ka, kb = parse_key(a), parse_key(b)
    if not ka or not kb:
        return None
    around = abs(ka[0] - kb[0])
    return min(around, 12 - around) + (ka[1] != kb[1])


def in_key(a: Track, b: Track) -> bool | None:
    """The usual harmonic mixing rule: same key, relative key or one step."""
    distance = key_distance(a.key, b.key)
    return None if distance is None else distance <= 1


def bpm_distance(a: Track, b: Track) -> float | None:
    """Percent tempo change, counting half and double time as the same tempo."""
    if not a.bpm or not b.bpm:
        return None
    low, high = sorted((a.bpm, b.bpm))
    return min(abs(low * f - high) / high * 100 for f in (1, 2))
