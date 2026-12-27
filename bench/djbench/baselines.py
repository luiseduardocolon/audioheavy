"""Contestants that need no model. An AI that can't beat them has learned nothing."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence

from .music import Track, bpm_distance, key_distance

Orderer = Callable[[Sequence[Track]], list[str]]


def shuffle(tracks: Sequence[Track], seed: int = 0) -> list[str]:
    """Keep the opener, shuffle the rest."""
    rest = [t.id for t in tracks[1:]]
    random.Random(seed).shuffle(rest)
    return [tracks[0].id, *rest]


def _greedy(tracks: Sequence[Track], cost: Callable[[Track, Track], tuple | float]) -> list[str]:
    left, order = list(tracks[1:]), [tracks[0]]
    while left:
        best = min(left, key=lambda t: (cost(order[-1], t), t.id))
        left.remove(best)
        order.append(best)
    return [t.id for t in order]


def key_sort(tracks: Sequence[Track]) -> list[str]:
    """Always play the nearest key next, then the nearest tempo."""

    def cost(a: Track, b: Track) -> tuple[float, float]:
        key, tempo = key_distance(a.key, b.key), bpm_distance(a, b)
        return (99 if key is None else key, 99 if tempo is None else tempo)

    return _greedy(tracks, cost)


def transition_cost(a: Track, b: Track) -> float:
    """The Curator's rule of thumb, 0 (seamless) to 1 (jarring).

    The Curator weighs harmony 40, tempo 30, energy 20 and popularity 10. The
    data has no popularity, so the other three share the whole weight. An
    unknown value costs the middle of the range.
    """
    key, tempo = key_distance(a.key, b.key), bpm_distance(a, b)
    harmony = 0.5 if key is None else [0, 0.1, 0.4, 0.7, 1, 1, 1, 1][key]
    speed = 0.5 if tempo is None else min(tempo / 8, 1)
    lift = 0.5 if a.energy is None or b.energy is None else min(abs(a.energy - b.energy) / 3, 1)
    return (4 * harmony + 3 * speed + 2 * lift) / 9


def curator(tracks: Sequence[Track]) -> list[str]:
    """Plan the whole set: start greedy, then reverse stretches while it helps."""
    by_id = {t.id: t for t in tracks}
    path = [by_id[i] for i in _greedy(tracks, transition_cost)]

    def cost(i: int, j: int) -> float:
        return transition_cost(path[i], path[j]) if j < len(path) else 0.0

    improved = True
    while improved:
        improved = False
        for i in range(1, len(path) - 1):
            for j in range(i + 1, len(path)):
                # Reversing a stretch only changes the joins at its two ends,
                # because a transition costs the same in both directions.
                gain = cost(i - 1, i) + cost(j, j + 1) - cost(i - 1, j) - cost(i, j + 1)
                if gain > 1e-9:
                    path[i : j + 1] = path[i : j + 1][::-1]
                    improved = True
    return [t.id for t in path]


BASELINES: dict[str, Orderer] = {"key-sort": key_sort, "curator": curator}
