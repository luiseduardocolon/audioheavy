"""AudioHeavy API: health and mix catalog endpoints."""

from __future__ import annotations

import os

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from . import mixcloud
from .catalog import filter_mixes, load_catalog
from .models import Health, MixesResponse

app = FastAPI(
    title="AudioHeavy API",
    version="0.1.0",
    description="Mix catalog for audioheavy.com. Reads data/mixes.json; can try Mixcloud live.",
)

# Public, read-only data: let the site (and anyone's page) read it, nothing else.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/api/health", response_model=Health)
def health() -> Health:
    return Health(status="ok", mixes=len(load_catalog().mixes))


@app.get("/api/mixes", response_model=MixesResponse)
def mixes(
    genre: str | None = None,
    bpm_min: float | None = Query(default=None, ge=60, le=200),
    bpm_max: float | None = Query(default=None, ge=60, le=200),
    key: str | None = Query(default=None, description="Camelot key, e.g. 8A"),
    live: bool = Query(default=False, description="Try Mixcloud first, fall back to local"),
) -> MixesResponse:
    source, items = "local", None
    if live:
        items = mixcloud.fetch_mixes_cached(os.environ.get("MIXCLOUD_USER", "audioheavymusic"))
        if items is not None:
            source = "mixcloud"
    if items is None:
        items = load_catalog().mixes
    items = filter_mixes(items, genre=genre, bpm_min=bpm_min, bpm_max=bpm_max, key=key)
    return MixesResponse(source=source, count=len(items), mixes=items)
