"""Pydantic schemas for the mix catalog."""

from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel, Field, HttpUrl, field_validator

CAMELOT = re.compile(r"^(1[0-2]|[1-9])[AB]$")


class Mix(BaseModel):
    slug: str
    title: str
    episode: int | None = None
    published: date | None = None
    duration_seconds: int | None = Field(default=None, ge=0)
    mixcloud_url: HttpUrl
    youtube_url: HttpUrl | None = None
    genres: list[str] = Field(default_factory=list)
    bpm_min: float | None = Field(default=None, ge=60, le=200)
    bpm_max: float | None = Field(default=None, ge=60, le=200)
    camelot_keys: list[str] = Field(default_factory=list)
    energy: int | None = Field(default=None, ge=1, le=10)
    featured: bool = False

    @field_validator("camelot_keys")
    @classmethod
    def _valid_keys(cls, keys: list[str]) -> list[str]:
        normalized = [k.strip().upper() for k in keys]
        bad = [k for k in normalized if not CAMELOT.match(k)]
        if bad:
            raise ValueError(f"not Camelot keys: {bad}")
        return normalized

    @field_validator("genres")
    @classmethod
    def _lower_genres(cls, genres: list[str]) -> list[str]:
        return [g.strip().lower() for g in genres if g.strip()]


class Catalog(BaseModel):
    artist: str
    updated: date
    source_note: str | None = None
    mixes: list[Mix]


class MixesResponse(BaseModel):
    source: str = Field(description="'local' or 'mixcloud'")
    count: int
    mixes: list[Mix]


class Health(BaseModel):
    status: str
    mixes: int
