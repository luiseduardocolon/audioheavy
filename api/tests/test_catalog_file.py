"""The real data/mixes.json must match both the JSON Schema and the Pydantic model."""

import json
from pathlib import Path

import jsonschema

from app.models import Catalog

ROOT = Path(__file__).resolve().parents[2]


def test_catalog_matches_schema_and_model():
    data = json.loads((ROOT / "data" / "mixes.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "data" / "mixes.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(data, schema)
    catalog = Catalog.model_validate(data)
    slugs = [m.slug for m in catalog.mixes]
    assert len(slugs) == len(set(slugs)), "duplicate slugs"
    assert sum(m.featured for m in catalog.mixes) == 1, "exactly one featured mix"
    for mix in catalog.mixes:
        if mix.bpm_min is not None and mix.bpm_max is not None:
            assert mix.bpm_min <= mix.bpm_max, mix.slug
