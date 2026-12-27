"""The description parser, and the real data/tracklists.json."""

import json
import re
from pathlib import Path

import jsonschema

from app.tracklists import parse_description

DATA = Path(__file__).resolve().parents[2] / "data"


def lines(pattern, count=7):
    return "\n".join(pattern.format(n=n) for n in range(1, count + 1))


def test_numbered_lines():
    text = "Also available via https://example.com\n\n" + lines("{n}. Song {n}  (Mix) - A & B ")
    assert parse_description(text)[:2] == ["Song 1 (Mix) - A & B", "Song 2 (Mix) - A & B"]


def test_a_name_may_start_with_a_number():
    assert parse_description(lines("0{n} 99 Problems {n}"))[0] == "99 Problems 1"
    assert parse_description(lines("1979 v{n} - Band"))[0] == "1979 v1 - Band"


def test_numbers_inside_one_line():
    text = " ".join(f"{n} Song 7{n} - Artist {n}x" for n in range(1, 9))
    assert parse_description(text + "\nHappy Holidays!")[6] == "Song 77 - Artist 7x"


def test_plain_lines():
    assert len(parse_description(lines("Song {n} - Artist"))) == 7


def test_blurbs_are_not_lists():
    assert parse_description("") == []
    assert parse_description("Moby - Lorde - Bad Bunny - Queen and many more") == []
    assert parse_description(lines("A {n} - B - C - D", 6)) == []


def test_real_file():
    data = json.loads((DATA / "tracklists.json").read_text(encoding="utf-8"))
    schema = json.loads((DATA / "tracklists.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(data, schema)
    text = json.dumps(data)
    assert not re.search(r"/Users/|\\.(mp3|wav|aiff?|flac)\\b|https?://", text)
