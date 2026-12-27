"""How close is a proposed order to the order the DJ played?

Three numbers, each from 0 to 1:

- order:       share of track pairs placed in the right order (0.5 is chance).
- transitions: share of the DJ's real back-to-back transitions that are kept.
- surprises:   the same, for only the transitions that break the harmonic
               mixing rule. A key sort can't find these; they are the DJ's own.

A set has no single right order, so none of these means much alone. Every
report puts them next to a random shuffle and a plain key and tempo sort.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations, pairwise

from .music import Track, in_key


@dataclass(frozen=True)
class Score:
    order: float
    transitions: float
    surprises: float | None  # None when the DJ broke no rule in this set


def score(played: Sequence[Track], proposed: Sequence[str]) -> Score:
    """Compare a proposed list of ids with the set as played.

    The opener is given to everyone, so pairs that include it don't count.
    """
    ids = [t.id for t in played]
    if sorted(ids) != sorted(proposed) or len(set(ids)) != len(ids):
        raise ValueError("the proposal must contain every track exactly once")
    if len(ids) < 3:
        raise ValueError("a set needs at least 3 tracks")
    if proposed[0] != ids[0]:
        raise ValueError("the proposal must start with the opener")
    position = {track_id: i for i, track_id in enumerate(proposed)}
    pairs = list(combinations(ids[1:], 2))
    right = sum(position[a] < position[b] for a, b in pairs)
    kept = [position[b.id] - position[a.id] == 1 for a, b in pairwise(played)]
    breaks = [k for k, (a, b) in zip(kept, pairwise(played), strict=True) if in_key(a, b) is False]
    return Score(
        order=right / len(pairs),
        transitions=sum(kept) / len(kept),
        surprises=sum(breaks) / len(breaks) if breaks else None,
    )
