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

from .models import MAX_TOKENS, ModelError, Reply, chat, load_alone, thinking_level
from .prepare import Library, described, recorded
from .run import Answers, against, load_sets, run_baselines, run_model

LM_STUDIO = "http://localhost:1234/v1"
CONTEXT = 16384  # tokens; the longest question and answer need about 10,000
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
    models = [row for row in rows if "against" in row]
    if models:
        lines += ["", "Transitions, in points against each baseline (95% interval):"]
    for row in models:
        gaps = [
            f"{name} {g['difference'] * 100:+.1f}"
            f" ({g['interval_95'][0] * 100:+.1f} to {g['interval_95'][1] * 100:+.1f})"
            for name, g in row["against"].items()
        ]
        lines.append(f"{row['name'][:24]:24} {', '.join(gaps)}, {len(row['invalid'])} invalid")
    return "\n".join(lines)


def contestant(name: str, args: argparse.Namespace) -> tuple[str, dict, dict]:
    """The model behind a name, the settings to send, and those set in the app.

    They come from contestants.toml if the name is listed there.
    """
    listed = {}
    if args.contestants.exists():
        listed = tomllib.loads(args.contestants.read_text(encoding="utf-8"))
    settings = dict(listed.get(name, {"thinking": args.thinking and [args.thinking]}))
    model = settings.pop("model", name)
    app = {k: settings.pop(k) for k in ("label", "context", "app") if k in settings}
    if wanted := settings.pop("thinking", None):
        if level := thinking_level(args.base_url, model, wanted):
            settings["thinking"] = level
        else:
            print(f"  {model} has no thinking switch in LM Studio, so it runs as it comes")
    if args.max_tokens != MAX_TOKENS:
        settings["max_tokens"] = args.max_tokens
    return model, settings, app


def publish(reports: list[Path], out: Path) -> int:
    """Turn reports into the small file behind the results page."""
    runs = []
    for path in reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        rows = []
        for c in report["contestants"]:
            scores = {k: c[k] for k in ("order", "transitions", "surprises")}
            row = {k: v if v is None else round(v, 4) for k, v in scores.items()}
            row = {"name": c["name"], "kind": c["kind"]} | row
            if c["kind"] == "model":
                row |= {
                    "label": c["settings"].get("label", c["name"]),
                    "invalid": len(c["invalid"]),
                    "seconds_per_set": round(c["seconds"] / report["sets"], 1),
                    "against_key_sort": {
                        "difference": round(c["against"]["key-sort"]["difference"], 4),
                        "interval_95": [
                            round(v, 4) for v in c["against"]["key-sort"]["interval_95"]
                        ],
                    },
                }
            rows.append(row)
        keep = {k: report[k] for k in ("date", "hardware", "sets", "latest")}
        runs.append(keep | {"contestants": rows})
    runs.sort(key=lambda run: -run["sets"])
    out.write_text(
        json.dumps({"runs": runs}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Saved {out}")
    return 0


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
    if args.sets.exists():  # lists taken from Rekordbox's history have no source file here
        now = json.loads(args.sets.read_text(encoding="utf-8"))["shows"]
        kept = {s: v for s, v in now.items() if v["order_from"] == "history" and s in published}
        shows = kept | shows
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
    page = commands.add_parser("publish", help="put reports on the site's results page")
    page.add_argument("reports", type=Path, nargs="+", help="files from results/, one per run")
    page.add_argument("--page", type=Path, default=Path("../data/benchmark.json"))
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
    run.add_argument("--fresh", action="store_true", help="ask these models again")
    run.add_argument(
        "--load",
        action="store_true",
        help="load each model first, alone and with one slot (unloads the others in LM Studio)",
    )
    run.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args(argv)

    if args.command == "prepare":
        return build(args)
    if args.command == "publish":
        return publish(args.reports, args.page)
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
    answers = Answers(args.out / "answers.json", fresh=args.fresh)
    left_out = {}
    for name in args.model:
        print(f"{name}: {len(sets)} sets")
        try:
            model, settings, app = contestant(name, args)
            if args.load:
                load_alone(model, app.get("context", CONTEXT))
            source = " ".join([args.base_url, *(f"{k}={settings[k]}" for k in sorted(settings))])
            if app.get("app"):
                source += f" app={app['app']}"

            def ask(content: str, model: str = model, settings: dict = settings) -> Reply:
                return chat(args.base_url, model, content, settings)

            row = run_model(model, sets, ask, answers=answers, source=source)
        except ModelError as exc:
            print(f"  Left out: {exc}", file=sys.stderr)
            left_out[name] = str(exc)
            continue
        except KeyboardInterrupt:
            print("\nStopped. Answers so far are kept: the same command carries on.")
            return 1
        versus = {b["name"]: against(row, b) for b in rows if b["kind"] == "baseline"}
        rows.append(
            row | {"name": name, "model": model, "settings": settings | app, "against": versus}
        )
    if len(left_out) == len(args.model):
        return 1
    now = datetime.now(UTC)
    result = {
        "date": now.astimezone().date().isoformat(),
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
    for name in left_out:
        print(f"{name} was left out, see above. Run the same command to try it again.")
    print(f"Saved {path}")
    return 1 if left_out else 0
