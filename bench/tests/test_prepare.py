import json

import pytest

from djbench import cli
from djbench.prepare import (
    Cue,
    CueTrack,
    Library,
    decode,
    energy,
    mixcloud_slug,
    parse_cue,
    played,
    track_data,
)

CUE = """REM DATE 2026-04-28 07:06 PM\r
REM RECORDED_BY "rekordbox-dj"\r
TITLE "0105"\r
PERFORMER "audioheavy"\r
FILE "01 0105.wav" WAVE\r
\tTRACK 01 AUDIO\r
\t\tTITLE "Olé "Live" (Remix)"\r
\t\tPERFORMER "Señor X"\r
\t\tFILE "/Music/01 ole.mp3" WAVE\r
\t\tINDEX 01 00:00:00\r
\tTRACK 02 AUDIO\r
\t\tTITLE "Two"\r
\t\tINDEX 01 00:03:10\r
"""

XML = """<DJ_PLAYLISTS><COLLECTION>
<TRACK Name="Ole Live Remix" Artist="Senor X" Location="file://localhost/M/01%20ole.mp3"
 Tonality="8A" AverageBpm="122.04" TotalTime="300"/>
<TRACK Name="Two" Artist="Ann" Location="file://localhost/a.mp3" Tonality="1A" AverageBpm="120"/>
<TRACK Name="Two" Artist="Bob" Location="file://localhost/b.mp3" Tonality="2A" AverageBpm="120"/>
</COLLECTION></DJ_PLAYLISTS>"""


@pytest.fixture
def library(tmp_path):
    path = tmp_path / "library.xml"
    path.write_text(XML)
    return Library(path)


def test_parse_cue():
    cue = parse_cue("0105.cue", CUE)
    assert (cue.title, cue.date, len(cue.tracks)) == ("0105", "2026-04-28 07:06 PM", 2)
    assert cue.tracks[0].title == 'Olé "Live" (Remix)' and cue.tracks[1].start == "00:03:10"


def test_header_only_cue_has_no_tracks():
    assert parse_cue("x.cue", CUE.split("\tTRACK")[0]).tracks == []


def test_decode_old_encodings():
    assert decode("Olé".encode("cp1252")) == decode("Olé".encode("utf-16")) == "Olé"


def test_library_match(library):
    cue = parse_cue("0105.cue", CUE)
    item, how = library.find(cue.tracks[0])
    assert how == "file" and track_data(item) == {
        "key": "8A",
        "bpm": 122.0,
        "seconds": 300,
        "energy": None,
    }
    assert library.find(CueTrack(title="ole live remix", artist="SEÑOR X"))[1] == "name"
    assert library.find(cue.tracks[1]) == (None, "ambiguous")
    assert library.find(CueTrack(title="Nope")) == (None, "missing")


def test_blends_count_once_and_skips_drop_out():
    log = [("A", "00:00:00"), ("B", "00:04:00"), ("A", "00:04:30"), ("B", "00:05:00")]
    log += [("Oops", "00:09:00"), ("C", "00:09:10"), ("Tease", "00:12:00"), ("D", "00:12:30")]
    cue = Cue("x", tracks=[CueTrack(title=t, start=s) for t, s in log])
    tracks = played(cue)
    assert [t.title for t in tracks] == ["A", "B", "C", "Tease", "D"]
    assert [t.title for t in tracks if t.brief] == ["Tease"]


def test_mixcloud_slug_matches_the_catalog():
    line = "REM SHARED_URL0 https://www.mixcloud.com/audioheavymusic/REC-2021-07-16_a/\r\n"
    assert mixcloud_slug("REM DATE x\r\n" + line) == "rec-2021-07-16-a"
    assert mixcloud_slug("REM SHARED_URL0 https://kuvo.com/djmix/1") is None


@pytest.mark.parametrize(
    ("comment", "value"),
    [
        ("8A - Energy 6 - www.example.com", 6),
        ("08A - 126 - 7", 7),
        ("8A - Energy 12", None),
        ("a note", None),
        ("", None),
    ],
)
def test_energy(comment, value):
    assert energy(comment) == value


def test_search_matches_names_typed_by_hand(library):
    item, how = library.search("Olé (Live Remix) - Señor X")
    assert how == "words" and item.get("Tonality") == "8A"
    assert library.search("Two - Ann Bob")[1] == "ambiguous"
    assert library.search("Something Else - Nobody") == (None, "missing")


def test_public_file_has_no_private_names_and_no_unpublished_sets(tmp_path):
    songs = "".join(
        f'<TRACK Name="Secret {n}" Artist="X" Location="file:///m/{n}.mp3" Tonality="{n}A"'
        f' AverageBpm="120" TotalTime="300" Comments="{n}A - Energy 6"/>'
        for n in range(1, 10)
    )
    library = tmp_path / "library.xml"
    library.write_text(f"<DJ_PLAYLISTS><COLLECTION>{songs}</COLLECTION></DJ_PLAYLISTS>")
    (tmp_path / "cues").mkdir()
    for name in ("live", "draft"):
        text = f"REM SHARED_URL0 https://www.mixcloud.com/me/{name}/\n"
        for n in range(1, 10):
            text += f'TRACK {n:02d} AUDIO\nTITLE "Secret {n}"\nPERFORMER "X"\n'
            text += f"INDEX 01 00:{n * 4:02d}:00\n"
        (tmp_path / "cues" / f"{name}.cue").write_text(text)
    catalog, names, out = (tmp_path / f"{n}.json" for n in ("mixes", "names", "tracklists"))
    catalog.write_text(json.dumps({"mixes": [{"slug": "live"}, {"slug": "typed"}]}))
    names.write_text(json.dumps({"live": ["Typed"], "typed": ["Secret 3 - X"], "gone": ["No"]}))
    argv = ["--sets", out, "prepare", "--cues", tmp_path / "cues", "--library", library]
    argv += ["--catalog", catalog, "--names", names, "--private", tmp_path / "private"]
    assert cli.main([str(a) for a in argv]) == 0
    shows = json.loads(out.read_text())["shows"]
    assert list(shows) == ["live", "typed"]
    assert shows["live"]["order_from"] == "recording" and len(shows["live"]["tracks"]) == 9
    assert shows["live"]["tracks"][0]["name"] == "Secret 1 - X"
    assert all(t["energy"] == 6 for t in shows["live"]["tracks"])
    assert shows["typed"]["tracks"][0]["name"] == "Secret 3 - X"
    assert shows["typed"]["tracks"][0]["key"] == "3A"
    assert "Secret 1" in (tmp_path / "private" / "report.json").read_text()

    # A list taken from Rekordbox's history survives a rebuild, unless a recording replaces it.
    shows["typed"]["order_from"] = shows["live"]["order_from"] = "history"
    shows["gone"] = shows["typed"]
    out.write_text(json.dumps({"shows": shows}))
    argv = [a for a in argv if a not in ("--names", names)]
    assert cli.main([str(a) for a in argv]) == 0
    origins = {s: v["order_from"] for s, v in json.loads(out.read_text())["shows"].items()}
    assert origins == {"live": "recording", "typed": "history"}
