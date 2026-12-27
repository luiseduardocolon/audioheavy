"""Run contestants over a file of sets and add up the results."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from statistics import fmean

from .baselines import BASELINES, shuffle
from .models import Reply, order, prompt
from .music import Track
from .score import Score, score

SHUFFLES = 200
MIN_TRACKS = 8
MIN_KNOWN = 0.9  # share of tracks with both a key and a tempo


def load_sets(path: Path) -> dict[str, list[Track]]:
    """The shows in data/tracklists.json that are complete enough to test on.

    Tracks are listed as played. They get fresh ids here, in shuffled order, so
    an id never gives a position away. Names are left out: they would test what
    a model has read, not how it orders a set.

    Only recorded shows count. An order typed on Mixcloud is for the site: its
    terms may not allow using text from its pages to test AI.
    """
    result = {}
    for slug, show in sorted(json.loads(path.read_text(encoding="utf-8"))["shows"].items()):
        if show["order_from"] != "recording":
            continue
        rows = show["tracks"]
        known = sum(bool(row["key"] and row["bpm"]) for row in rows)
        if len(rows) < MIN_TRACKS or known / len(rows) < MIN_KNOWN:
            continue
        labels = [f"t{n:02d}" for n in range(1, len(rows) + 1)]
        random.Random(f"ids:{slug}").shuffle(labels)
        result[slug] = [
            Track(label, row["key"], row["bpm"], row["seconds"], row["energy"])
            for label, row in zip(labels, rows, strict=True)
        ]
    return result


def hand_out(played: Sequence[Track]) -> list[Track]:
    """What a contestant gets: the opener, then the rest sorted by id."""
    return [played[0], *sorted(played[1:], key=lambda t: t.id)]


def average(scores: Sequence[Score]) -> dict[str, float | None]:
    surprises = [s.surprises for s in scores if s.surprises is not None]
    return {
        "order": fmean(s.order for s in scores),
        "transitions": fmean(s.transitions for s in scores),
        "surprises": fmean(surprises) if surprises else None,
    }


def chance(played: Sequence[Track]) -> Score:
    """The average score of many random shuffles of this set."""
    return Score(**average([score(played, shuffle(played, n)) for n in range(SHUFFLES)]))


def interval(scores: Sequence[Score], field: str, draws: int = 2000) -> list[float] | None:
    """A 95% bootstrap interval over sets: how much the set list alone matters."""
    values = [v for s in scores if (v := getattr(s, field)) is not None]
    if len(values) < 2:
        return None
    rng = random.Random(0)
    means = sorted(fmean(rng.choices(values, k=len(values))) for _ in range(draws))
    return [means[int(draws * 0.025)], means[int(draws * 0.975)]]


def entry(name: str, kind: str, scores: dict[str, Score], **extra) -> dict:
    values = list(scores.values())
    return {
        "name": name,
        "kind": kind,
        **average(values),
        "transitions_95": interval(values, "transitions"),
        "per_set": {k: asdict(v) for k, v in scores.items()},
        **extra,
    }


def run_baselines(sets: dict[str, list[Track]]) -> list[dict]:
    rows = [entry("shuffle", "baseline", {k: chance(v) for k, v in sets.items()})]
    for name, orderer in BASELINES.items():
        scores = {k: score(v, orderer(hand_out(v))) for k, v in sets.items()}
        rows.append(entry(name, "baseline", scores))
    return rows


class Answers:
    """Answers kept on disk as they come, so a stopped run picks up where it was.

    An answer counts only for the same model, address and question, so a change
    to a set or to the prompt asks again.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.kept: dict[str, dict] = {}
        if path and path.exists():
            self.kept = json.loads(path.read_text(encoding="utf-8"))

    def get(
        self, source: str, tracks: Sequence[Track], ask: Callable[[str], Reply]
    ) -> tuple[list[str] | None, list[Reply]]:
        key = hashlib.sha256(f"{source}\n{prompt(tracks)}".encode()).hexdigest()
        if key not in self.kept:
            proposal, replies = order(tracks, ask)
            self.kept[key] = {
                "order": proposal,
                "replies": [[r.seconds, r.output_tokens, r.timed_out, r.cut_off] for r in replies],
            }
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                partial = self.path.with_suffix(".tmp")
                partial.write_text(json.dumps(self.kept), encoding="utf-8")
                partial.replace(self.path)
        found = self.kept[key]
        return found["order"], [Reply("", *numbers) for numbers in found["replies"]]


def run_model(
    name: str,
    sets: dict[str, list[Track]],
    ask: Callable[[str], Reply],
    log: Callable[[str], None] = print,
    answers: Answers | None = None,
    source: str = "",
) -> dict:
    """An invalid answer scores what a shuffle would, and is counted."""
    answers = answers or Answers()
    scores, replies, invalid = {}, [], []
    for number, (set_id, played) in enumerate(sets.items(), start=1):
        proposal, new = answers.get(f"{source} {name}", hand_out(played), ask)
        replies += new
        if proposal is None:
            invalid.append(set_id)
        scores[set_id] = chance(played) if proposal is None else score(played, proposal)
        kept = scores[set_id].transitions
        found = f"{kept:.0%} of transitions"
        if proposal is None:
            found = "no valid order"
            if new[-1].timed_out or new[-1].cut_off:
                found = "no answer in time" if new[-1].timed_out else "answer never ended"
        took = sum(r.seconds for r in new)
        log(f"  {number}/{len(sets)} {set_id}: {found}, {took:.0f} s")
    seconds = sum(r.seconds for r in replies)
    counted = [r for r in replies if r.output_tokens is not None]
    spent = sum(r.seconds for r in counted)
    speed = sum(r.output_tokens for r in counted) / spent if spent else None
    return entry(
        name,
        "model",
        scores,
        invalid=invalid,
        seconds=round(seconds, 1),
        output_tokens_per_second=round(speed, 1) if speed else None,
    )
