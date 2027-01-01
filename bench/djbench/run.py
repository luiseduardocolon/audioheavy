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
from .models import ModelError, Reply, order, problem, prompt
from .music import Track
from .score import Score, score

SHUFFLES = 200
RUNAWAYS = 2  # first answers that hit the limit before a model is given up on
MIN_TRACKS = 8
MIN_KNOWN = 0.9  # share of tracks with both a key and a tempo


def load_sets(path: Path) -> dict[str, list[Track]]:
    """The shows in data/tracklists.json that are complete enough to test on.

    Tracks are listed as played. They get fresh ids here, in shuffled order, so
    an id never gives a position away. Names are left out: they would test what
    a model has read, not how it orders a set.

    Songs marked brief were on for under 45 seconds, and are left out.

    Only recorded shows count. An order typed on Mixcloud is for the site: its
    terms may not allow using text from its pages to test AI. An order from
    Rekordbox's history is for the site too: it isn't a log of the recording.
    """
    result = {}
    for slug, show in sorted(json.loads(path.read_text(encoding="utf-8"))["shows"].items()):
        if show["order_from"] != "recording":
            continue
        rows = [row for row in show["tracks"] if not row.get("brief")]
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


def against(row: dict, baseline: dict, draws: int = 10000) -> dict:
    """How much better this row does on transitions, set by set, with a 95% interval.

    Comparing the same sets cancels out how hard each one is, so this says more
    than two separate averages do.
    """
    theirs = baseline["per_set"]
    gaps = [v["transitions"] - theirs[k]["transitions"] for k, v in row["per_set"].items()]
    rng = random.Random(0)
    means = sorted(fmean(rng.choices(gaps, k=len(gaps))) for _ in range(draws))
    return {
        "difference": fmean(gaps),
        "interval_95": [means[int(draws * 0.025)], means[int(draws * 0.975)]],
    }


def run_baselines(sets: dict[str, list[Track]]) -> list[dict]:
    rows = [entry("shuffle", "baseline", {k: chance(v) for k, v in sets.items()})]
    for name, orderer in BASELINES.items():
        scores = {k: score(v, orderer(hand_out(v))) for k, v in sets.items()}
        rows.append(entry(name, "baseline", scores))
    return rows


class Answers:
    """Answers kept on disk as they come, so a stopped run picks up where it was.

    An answer counts only for the same model, address, settings and question, so
    a change to a set or to the prompt asks again. `fresh` asks again too, but
    only what this run needs: other models keep their answers.
    """

    def __init__(self, path: Path | None = None, fresh: bool = False) -> None:
        self.path = path
        self.fresh = fresh
        self.asked: set[str] = set()
        self.kept: dict[str, dict] = {}
        if path and path.exists():
            self.kept = json.loads(path.read_text(encoding="utf-8"))

    def key(self, source: str, tracks: Sequence[Track]) -> str:
        return hashlib.sha256(f"{source}\n{prompt(tracks)}".encode()).hexdigest()

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            partial = self.path.with_suffix(".tmp")
            partial.write_text(json.dumps(self.kept), encoding="utf-8")
            partial.replace(self.path)

    def forget(self, source: str, tracks: Sequence[Track]) -> None:
        self.kept.pop(self.key(source, tracks), None)
        self.save()

    def get(
        self, source: str, tracks: Sequence[Track], ask: Callable[[str], Reply]
    ) -> tuple[list[str] | None, list[Reply], str | None]:
        """The order, the replies, and what was wrong if there is no valid order."""
        key = self.key(source, tracks)
        if key not in self.kept or (self.fresh and key not in self.asked):
            proposal, replies = order(tracks, ask)
            self.kept[key] = {
                "order": proposal,
                "replies": [
                    [r.seconds, r.output_tokens, r.timed_out, r.cut_off, r.thinking_tokens]
                    for r in replies
                ],
            }
            if proposal is None:
                # The prompt has no names in it, so neither does the answer.
                self.kept[key]["problem"] = problem(replies[-1].text, tracks)
                self.kept[key]["last_words"] = replies[-1].text[-500:]
            self.asked.add(key)
            self.save()
        found = self.kept[key]
        replies = [Reply("", *numbers) for numbers in found["replies"]]
        return found["order"], replies, found.get("problem")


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
    scores, replies, invalid, runaways = {}, [], {}, []
    for number, (set_id, played) in enumerate(sets.items(), start=1):
        key = f"{source} {name}"
        proposal, new, fault = answers.get(key, hand_out(played), ask)
        replies += new
        scores[set_id] = chance(played) if proposal is None else score(played, proposal)
        found = f"{scores[set_id].transitions:.0%} of transitions"
        if proposal is None:
            if new[-1].timed_out or new[-1].cut_off:
                fault = "no answer in time" if new[-1].timed_out else "answer never ended"
            invalid[set_id] = fault or "not a valid order"
            found = f"no valid order, {invalid[set_id]}"
        took = sum(r.seconds for r in new)
        log(f"  {number}/{len(sets)} {set_id}: {found}, {took:.0f} s")
        if new[-1].cut_off and len(runaways) == number - 1:
            runaways.append(played)
        if len(runaways) == RUNAWAYS:
            for tracks in runaways:
                answers.forget(key, hand_out(tracks))
            raise ModelError(
                f"{name} never finished its first {RUNAWAYS} answers, so it is probably still "
                "thinking. If LM Studio has a Reasoning Budget for it, tick that and set it to 0. "
                "If not, try skip_thinking = true in contestants.toml"
            )
    seconds = sum(r.seconds for r in replies)
    counted = [r for r in replies if r.output_tokens is not None]
    spent = sum(r.seconds for r in counted)
    speed = sum(r.output_tokens for r in counted) / spent if spent else None
    thought = [r.thinking_tokens for r in replies if r.thinking_tokens is not None]
    return entry(
        name,
        "model",
        scores,
        invalid=invalid,
        requests=len(replies),
        thinking_tokens=round(fmean(thought)) if thought else None,
        seconds=round(seconds, 1),
        output_tokens_per_second=round(speed, 1) if speed else None,
    )
