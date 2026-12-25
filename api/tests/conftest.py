import json

import pytest

SAMPLE = {
    "artist": "AudioHeavy",
    "updated": "2026-12-25",
    "mixes": [
        {
            "slug": "alpha",
            "title": "Alpha",
            "mixcloud_url": "https://www.mixcloud.com/audioheavymusic/alpha/",
            "genres": ["Tropical House", "afro house"],
            "bpm_min": 118,
            "bpm_max": 122,
            "camelot_keys": ["8a", "9A"],
            "featured": True,
        },
        {
            "slug": "beta",
            "title": "Beta",
            "mixcloud_url": "https://www.mixcloud.com/audioheavymusic/beta/",
            "genres": ["deep house"],
            "bpm_min": None,
            "bpm_max": None,
            "camelot_keys": [],
        },
    ],
}


@pytest.fixture
def sample_catalog(tmp_path, monkeypatch):
    path = tmp_path / "mixes.json"
    path.write_text(json.dumps(SAMPLE), encoding="utf-8")
    monkeypatch.setenv("AUDIOHEAVY_DATA", str(path))
    return path
