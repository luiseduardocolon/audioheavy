"""Load the local catalog and filter it."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from .models import Catalog, Mix

DEFAULT_DATA = Path(__file__).resolve().parents[2] / "data" / "mixes.json"


def data_path() -> Path:
    return Path(os.environ.get("AUDIOHEAVY_DATA", DEFAULT_DATA))


@lru_cache(maxsize=4)
def _load(path: str, mtime: float) -> Catalog:
    return Catalog.model_validate_json(Path(path).read_text(encoding="utf-8"))


def load_catalog() -> Catalog:
    path = data_path()
    return _load(str(path), path.stat().st_mtime)


def filter_mixes(
    mixes: list[Mix],
    genre: str | None = None,
    bpm_min: float | None = None,
    bpm_max: float | None = None,
    key: str | None = None,
) -> list[Mix]:
    """Filter mixes. A mix with unknown BPM never matches a BPM filter."""
    result = []
    for mix in mixes:
        if genre and genre.strip().lower() not in mix.genres:
            continue
        if bpm_min is not None and (mix.bpm_max is None or mix.bpm_max < bpm_min):
            continue
        if bpm_max is not None and (mix.bpm_min is None or mix.bpm_min > bpm_max):
            continue
        if key and key.strip().upper() not in mix.camelot_keys:
            continue
        result.append(mix)
    return result
