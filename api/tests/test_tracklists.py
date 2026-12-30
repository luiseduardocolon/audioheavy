"""The real data/tracklists.json."""

import json
import re
from pathlib import Path

import jsonschema

DATA = Path(__file__).resolve().parents[2] / "data"


def test_real_file():
    data = json.loads((DATA / "tracklists.json").read_text(encoding="utf-8"))
    schema = json.loads((DATA / "tracklists.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(data, schema)
    text = json.dumps(data)
    assert not re.search(r"/Users/|\\.(mp3|wav|aiff?|flac)\\b|https?://", text)
