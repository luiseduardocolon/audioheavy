import csv
import json
from datetime import date

import httpx
import jsonschema
import pytest

from app import sync

TODAY = date(2027, 1, 3)


def show(slug, name="A mix", **extra):
    return {
        "url": f"https://www.mixcloud.com/audioheavymusic/{slug}/",
        "name": name,
        "created_time": "2026-12-19T18:00:00Z",
        "audio_length": 1976,
        "tags": [{"name": "Tropical House"}],
        "play_count": 10,
        **extra,
    }


def catalog(*slugs, **fields):
    mixes = [{**sync.new_entry(show(s)), "featured": i == 0, **fields} for i, s in enumerate(slugs)]
    return {"artist": "AudioHeavy", "updated": "2026-12-25", "mixes": mixes}


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_all_follows_paging():
    def handler(request):
        if request.url.path == "/u/":
            return httpx.Response(200, json={"follower_count": 7})
        if "offset" in request.url.params:
            return httpx.Response(200, json={"data": [show("two")], "paging": {}})
        nxt = f"{sync.API}/u/cloudcasts/?offset=1"
        return httpx.Response(200, json={"data": [show("one")], "paging": {"next": nxt}})

    profile, shows = sync.fetch_all(client(handler), "u")
    assert profile["follower_count"] == 7
    assert [sync.slug_of(s) for s in shows] == ["one", "two"]


def test_fetch_all_rejects_foreign_paging_link():
    def handler(request):
        page = {"data": [show("one")], "paging": {"next": "https://example.com/x"}}
        return httpx.Response(200, json=page)

    with pytest.raises(sync.SyncError):
        sync.fetch_all(client(handler), "u")


def test_rate_limit_waits_as_asked():
    waits, calls = [], []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(403, headers={"Retry-After": "3"})
        return httpx.Response(200, json={"ok": True})

    assert sync._get(client(handler), sync.API, sleep=waits.append) == {"ok": True}
    assert waits == [3]


def test_merge_adds_new_and_never_overwrites():
    cat = catalog("ventana", title="My own title", bpm_min=120, bpm_max=124, published=None)
    cat, added, filled = sync.merge(
        cat, [show("Ventana", "Changed"), show("New_Mix", "x - episode 133")], TODAY
    )
    by = {m["slug"]: m for m in cat["mixes"]}
    assert added == ["new-mix"] and filled == ["ventana"]
    assert by["ventana"]["title"] == "My own title" and by["ventana"]["bpm_min"] == 120
    assert by["ventana"]["published"] == "2026-12-19"
    assert by["new-mix"]["episode"] == 133 and by["new-mix"]["bpm_min"] is None
    assert cat["updated"] == "2027-01-03"


def test_merge_without_changes_leaves_catalog_alone():
    cat = catalog("ventana")
    before = json.dumps(cat)
    cat, added, filled = sync.merge(cat, [show("ventana")], TODAY)
    assert (added, filled) == ([], []) and json.dumps(cat) == before


def test_merge_stops_on_slug_clash():
    with pytest.raises(sync.SyncError):
        sync.merge(catalog("a-b"), [show("a_b")], TODAY)


def test_merged_catalog_matches_schema():
    cat, _, _ = sync.merge(catalog("ventana"), [show("New_Mix", tags=[])], TODAY)
    schema = json.loads((sync.ROOT / "data" / "mixes.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(cat, schema)


def test_metrics_append_and_same_day_rerun(tmp_path):
    path = tmp_path / "metrics.csv"
    hidden = show("hidden")
    del hidden["play_count"]
    for day in (date(2026, 12, 27), TODAY, TODAY):
        rows = sync.metric_rows({"follower_count": 7}, [show("one"), hidden], day)
        sync.write_metrics(path, rows)
    rows = list(csv.DictReader(path.open()))
    assert len(rows) == 6
    assert rows[0]["slug"] == "_profile" and rows[0]["followers"] == "7"
    assert rows[1]["plays"] == "10" and rows[2]["plays"] == ""


def test_main_writes_nothing_on_failure(tmp_path, monkeypatch, capsys):
    def boom(*_):
        raise sync.SyncError("down")

    monkeypatch.setattr(sync, "fetch_all", boom)
    monkeypatch.setattr(sync, "METRICS", tmp_path / "metrics.csv")
    assert sync.main([]) == 1
    assert not (tmp_path / "metrics.csv").exists()
    assert "nothing written" in capsys.readouterr().err


def test_dry_run_lists_changes_and_writes_nothing(tmp_path, monkeypatch, capsys):
    path = tmp_path / "mixes.json"
    path.write_text(json.dumps(catalog("ventana")))
    monkeypatch.setattr(sync, "fetch_all", lambda *_: ({}, [show("ventana"), show("nueva")]))
    monkeypatch.setattr(sync, "add_tracklists", lambda *_: ["nueva"])
    monkeypatch.setattr(sync, "CATALOG", path)
    monkeypatch.setattr(sync, "METRICS", tmp_path / "metrics.csv")
    before = path.read_text()
    assert sync.main(["--dry-run"]) == 0
    assert "Would add: nueva" in capsys.readouterr().out
    assert path.read_text() == before and not (tmp_path / "metrics.csv").exists()


def track(bpm, key="8A", energy=6):
    return {"name": None, "key": key, "bpm": bpm, "seconds": 300, "energy": energy}


def test_add_tracklists_reads_only_shows_without_one():
    asked = []

    def handler(request):
        asked.append(request.url.path)
        text = "\n".join(f"{n} Song {n} - Artist" for n in range(1, 8))
        return httpx.Response(
            200, json={"description": text if "new" in request.url.path else "Hi"}
        )

    shows = [show(s, key=f"/u/{s}/") for s in ("old", "new", "blurb")]
    lists = {"shows": {"old": {"order_from": "recording", "tracks": []}}}
    assert sync.add_tracklists(lists, client(handler), shows) == ["new"]
    assert asked == ["/u/new/", "/u/blurb/"]
    first = lists["shows"]["new"]["tracks"][0]
    assert first["name"] == "Song 1 - Artist" and first["bpm"] is None
    assert "blurb" not in lists["shows"]


def test_fill_music_folds_half_time_and_keeps_what_is_there():
    tracks = [track(124), track(62.5, "10B"), track(120, "9A", 7), track(None)]
    lists = {"shows": {"ventana": {"tracks": tracks}, "mine": {"tracks": tracks}}}
    cat = catalog("ventana", "mine", "none")
    cat["mixes"][1].update(bpm_min=100, bpm_max=101, camelot_keys=["1A"], energy=3)
    assert sync.fill_music(cat, lists) == ["ventana"]
    first = cat["mixes"][0]
    assert (first["bpm_min"], first["bpm_max"], first["energy"]) == (120, 125, 6)
    assert first["camelot_keys"] == ["8A", "9A", "10B"]
    assert cat["mixes"][1]["bpm_min"] == 100 and cat["mixes"][2]["bpm_min"] is None


def test_mostly_unknown_shows_get_no_summary():
    assert sync.summarize([track(120), track(None), track(None)]) == {}
