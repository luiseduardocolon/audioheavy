"""Command line: `djbench baselines` and `djbench run --model NAME`."""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import tomllib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from .models import MAX_TOKENS, ModelError, Reply, chat, thinking_level
from .prepare import Library, described, recorded
from .run import Answers, load_sets, run_baselines, run_model

LM_STUDIO = "http://localhost:1234/v1"
NOTE = (
    "Tracks in the order played. Keys (Camelot) and tempos are Rekordbox's analysis, energy (1 to "
    "10) is Mixed In Key's. Names "
    "are the DJ's own from Mixcloud, or the files' tags tidied to the same style."
)


def hardware() -> str:
    """Chip and memory, never the computer's name."""
    if platform.system() == "Darwin":

        def read(name: str) -> str:
            return subprocess.run(
                ["sysctl", "-n", name], capture_output=True, text=True, check=False
            ).stdout.strip()

        chip, memory = read("machdep.cpu.brand_string"), read("hw.memsize")
        if chip and memory.isdigit():
            return f"{chip}, {int(memory) // 2**30} GB"
    return f"{platform.system()} {platform.machine()}"


def table(rows: list[dict]) -> str:
    lines = [f"{'':24} {'order':>6} {'transitions':>12} {'surprises':>10} {'tok/s':>6}"]
    for row in rows:
        surprises = "-" if row["surprises"] is None else f"{row['surprises']:.0%}"
        speed = row.get("output_tokens_per_second") or "-"
        lines.append(
            f"{row['name'][:24]:24} {row['order']:>6.0%} {row['transitions']:>12.0%}"
            f" {surprises:>10} {speed:>6}"
        )
    return "\n".join(lines)


def contestant(name: str, args: argparse.Namespace) -> tuple[str, dict]:
    """The model behind a name, and its settings: from contestants.toml if listed there."""
    listed = {}
    if args.contestants.exists():
        listed = tomllib.loads(args.contestants.read_text(encoding="utf-8"))
    settings = dict(listed.get(name, {"thinking": args.thinking and [args.thinking]}))
    model = settings.pop("model", name)
    if wanted := settings.pop("thinking", None):
        if level := thinking_level(args.base_url, model, wanted):
            settings["thinking"] = level
        else:
            print(f"  {model} has no thinking switch in LM Studio, so it runs as it comes")
    if args.max_tokens != MAX_TOKENS:
        settings["max_tokens"] = args.max_tokens
    return model, settings


def latest(sets: dict, catalog: Path, count: int) -> dict:
    """The most recently published sets, newest first."""
    mixes = json.loads(catalog.read_text(encoding="utf-8"))["mixes"]
    dates = {m["slug"]: m["published"] or "" for m in mixes}
    return {k: sets[k] for k in sorted(sets, key=lambda k: dates.get(k, ""), reverse=True)[:count]}


def build(args: argparse.Namespace) -> int:
    published = {m["slug"] for m in json.loads(args.catalog.read_text(encoding="utf-8"))["mixes"]}
    library = Library(args.library)
    fixes = json.loads(args.corrections.read_text(encoding="utf-8")) if args.corrections else {}
    shows, report = recorded(args.cues, library, published, fixes)
    if args.names:
        lists = json.loads(args.names.read_text(encoding="utf-8"))
        # A recording is a log of what was played, so it wins over a typed list.
        shows = described({s: n for s, n in lists.items() if s in published}, library) | shows
    args.private.mkdir(parents=True, exist_ok=True)
    (args.private / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    data = {
        "updated": datetime.now(UTC).date().isoformat(),
        "source_note": NOTE,
        "shows": dict(sorted(shows.items())),
    }
    args.sets.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    origins = Counter(show["order_from"] for show in shows.values())
    print(f"{len(shows)} of {len(published)} shows: {dict(origins)}")
    print(f"Saved {args.sets}, and names and matches in {args.private}: keep that private")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="djbench", description="Rebuild a DJ's set order.")
    parser.add_argument("--sets", type=Path, default=Path("../data/tracklists.json"))
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="build data/tracklists.json")
    prep.add_argument("--cues", type=Path, required=True, help="folder of .cue files")
    prep.add_argument("--library", type=Path, required=True, help="Rekordbox XML export")
    prep.add_argument("--catalog", type=Path, default=Path("../data/mixes.json"))
    prep.add_argument("--names", type=Path, help="JSON of show slug to names, from Mixcloud")
    prep.add_argument(
        "--corrections", type=Path, help='JSON of "raw title - raw artist" to the right name'
    )
    prep.add_argument("--private", type=Path, default=Path("private"))
    commands.add_parser("baselines", help="score the contestants that need no model")
    run = commands.add_parser("run", help="score one or more models, and the baselines")
    run.add_argument(
        "--model",
        action="append",
        required=True,
        help="a name from contestants.toml, or any model; repeat",
    )
    run.add_argument("--base-url", default=LM_STUDIO, help=f"default: {LM_STUDIO} (LM Studio)")
    run.add_argument("--contestants", type=Path, default=Path("contestants.toml"))
    run.add_argument("--latest", type=int, metavar="N", help="only the N newest sets")
    run.add_argument("--limit", type=int, help="only the first N sets, for a quick try")
    run.add_argument(
        "--thinking",
        choices=["off", "low", "medium", "high", "on"],
        help="how much the model may think first (LM Studio only; default: the model's own)",
    )
    run.add_argument("--max-tokens", type=int, default=MAX_TOKENS, help="longest answer allowed")
    run.add_argument("--fresh", action="store_true", help="ask again, ignoring kept answers")
    run.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args(argv)

    if args.command == "prepare":
        return build(args)
    if not args.sets.exists():
        parser.error(f"no sets file at {args.sets}")
    sets = load_sets(args.sets)
    if args.command == "baselines":
        print(table(run_baselines(sets)))
        return 0

    if args.latest:
        sets = latest(sets, args.sets.with_name("mixes.json"), args.latest)
    sets = dict(list(sets.items())[: args.limit])
    rows = run_baselines(sets)
    kept = args.out / "answers.json"
    if args.fresh:
        kept.unlink(missing_ok=True)
    answers = Answers(kept)
    try:
        for name in args.model:
            print(f"{name}: {len(sets)} sets")
            model, settings = contestant(name, args)
            source = " ".join([args.base_url, *(f"{k}={settings[k]}" for k in sorted(settings))])

            def ask(content: str, model: str = model, settings: dict = settings) -> Reply:
                return chat(args.base_url, model, content, settings)

            row = run_model(model, sets, ask, answers=answers, source=source)
            rows.append(row | {"name": name, "model": model, "settings": settings})
    except (ModelError, KeyboardInterrupt) as exc:
        reason = str(exc) or "you stopped it"
        print(f"\nStopped: {reason}", file=sys.stderr)
        print("Answers so far are kept. Run the same command to carry on.", file=sys.stderr)
        return 1
    now = datetime.now(UTC)
    result = {
        "date": now.date().isoformat(),
        "hardware": hardware(),
        "sets": len(sets),
        "latest": args.latest,
        "partial": args.limit is not None,
        "contestants": rows,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{now:%Y-%m-%dT%H%M%SZ}.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(table(rows))
    print(f"Saved {path}")
    return 0
