# AudioHeavy API

Minimal FastAPI service over `data/mixes.json`. Not deployed yet.

```bash
cd api
uv sync
uv run uvicorn app.main:app --reload   # http://127.0.0.1:8000/docs
uv run pytest
uv run ruff check .
```

Endpoints:

- `GET /api/health` → `{"status": "ok", "mixes": <count>}`
- `GET /api/mixes` → the catalog. Filters: `genre`, `bpm_min`, `bpm_max`, `key` (Camelot, e.g. `8A`).
  `live=true` tries Mixcloud's public API first and falls back to the local JSON on any error.

Settings (environment variables):

- `AUDIOHEAVY_DATA`: path to the catalog JSON (default: `../data/mixes.json`)
- `MIXCLOUD_USER`: Mixcloud username (default: `audioheavymusic`)

## Mixcloud sync

```bash
uv run python -m app.sync --dry-run   # report only
uv run python -m app.sync             # update ../data/mixes.json and ../data/metrics.csv
```
