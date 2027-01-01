# 🎧 AudioHeavy

**Tropical-centered house mixes by Luis Eduardo Colon, with an open mix catalog and a browser-side Vibe / BPM Matcher.**

Live site: [audioheavy.com](https://audioheavy.com)

## Live vs. planned

| Part | Status |
|------|--------|
| Static set hub (featured player, archive, matcher, JSON-LD, Open Graph) | ✅ Live on GitHub Pages |
| Show pages (`show/`), artist pages (`artists/`): full track lists, set map, YouTube option | ✅ Live on GitHub Pages |
| Mix catalog `data/mixes.json` + JSON Schema | ✅ 134 shows, 116 with BPM and keys from Rekordbox |
| Weekly Mixcloud sync (`api/app/sync.py`): opens a PR with new mixes and `data/metrics.csv` | ✅ Runs on Mondays |
| Track lists `data/tracklists.json`: key, tempo, length and energy of every track, in played order | ✅ 121 of 134 shows; every track named |
| [DJ benchmark](bench/README.md): can a model on a laptop rebuild a set? | ✅ Five contestants from four makers scored; results on `benchmark/` |
| CI: HTML validation, matcher tests, API tests, secret scan | ✅ Runs on every push and PR |
| FastAPI + uv API (`api/`) | ✅ Live on Railway |
| Cloudflare DNS (DNS only) + Web Analytics (JS snippet) | ✅ Live; audioheavy.org redirects here. See [docs/cloudflare-dns-checklist.md](docs/cloudflare-dns-checklist.md) |
| API hosting (Railway, standard container) | ✅ Deploys on merge; guide in [docs/railway-first-deploy.md](docs/railway-first-deploy.md) |
| Curator (harmonic ordering), Ask AudioHeavy, MCP server | 🔜 Planned |
| Merch (Stripe + Printful) | 🔜 Planned |

## Architecture

```
Browser
  |-- audioheavy.com (GitHub Pages)
  |     index.html + css/ + js/hub.js
  |     '-- fetch data/mixes.json --> render player, archive, matcher (js/lib/matcher.js)
  |
  '-- (planned) /api --> FastAPI container (api/)
                          |-- GET /api/health
                          '-- GET /api/mixes  (local JSON, optional live Mixcloud read with fallback)

GitHub Actions: site job (html-validate, node --test, gitleaks) + api job (ruff, pytest)
DNS records as code: dns/records.yaml
```

The matcher never invents data: a mix without BPM or key never matches a BPM or key filter, and the page says how many mixes have that data so far. Harmonic matching follows the Camelot wheel (same key, relative major/minor, one step either way).

## Show and artist pages

`show/?s=<slug>` and `artists/?a=<name>` are single pages that read the data files in the browser, so a new show needs no build step.

- `data/tracklists.json` has the tracks in the order played: name, key, tempo, energy.
- `data/playback.json` has the second each track starts and the id of the show's YouTube copy. Rebuild it with `tools/build_playback.py` whenever the track lists are rebuilt from the recordings. If the two stop lining up, a test fails, and the page falls back to a list that can't be clicked.
- A show page has the full track list, and Mixcloud doesn't approve one next to its embedded player. So the page links to Mixcloud and a test keeps its player out. The home page still has the player, with no list.
- `BANNER` in `js/config.js` lists the shows whose covers take turns on the home page.
- `assets/covers/` holds two sizes of every cover, copied from Mixcloud by `uv run tools/covers.py`. The weekly sync runs it, so a new show arrives with its cover. `data/covers.json` has the point each close-up moves toward. Points set by hand there stay.
- YouTube loads only when a visitor picks it.

## Local development

```bash
# Site: any static server
python3 -m http.server 8080        # http://localhost:8080
npm test                           # matcher unit tests (Node 22+)
npx html-validate "**/*.html"

# API
cd api
uv sync
uv run uvicorn app.main:app --reload   # http://127.0.0.1:8000/docs
uv run pytest
uv run ruff check .
```

## Updating the catalog

Edit `data/mixes.json`. The schema in `data/mixes.schema.json` and the API's Pydantic models both validate it in CI. Exactly one mix has `"featured": true`; it loads in the player. BPM range, Camelot keys and energy (1–10) are `null` / empty until filled from Rekordbox.

### Weekly Mixcloud sync

`.github/workflows/mixcloud-sync.yml` reads the public Mixcloud API every Monday and opens one pull request. It adds missing shows, fills missing dates and lengths, and never overwrites anything already in the catalog. Plays, favorites and followers go into `data/metrics.csv`; a blank means Mixcloud didn't share the number.

One setting has to be on for it to open pull requests: *Settings → Actions → General → Workflow permissions → Allow GitHub Actions to create and approve pull requests*. To run it early, use *Actions → Mixcloud sync → Run workflow*.

### Track lists

`data/tracklists.json` is built by `bench/` from Rekordbox recordings, and from the lists written in Mixcloud descriptions for shows whose recording has none. The weekly sync no longer copies lists from Mixcloud: a new show gets its list from its own recording. When Rekordbox saves a recording without its tracks, the list comes from Rekordbox's history instead, marked `"order_from": "history"`. It has the order and no start times. Published shows only; names are the ones typed on Mixcloud, or the files' tags tidied to the same style.

## Brand

AUDIOHEAVY header in Paradox (`assets/Paradox.ttf`), habanero orange gradient (`#ff6a00` → `#ff8c1a` → `#ff5500`), set at -0.02em to match the logo. One accent orange (`#f6821f`, shared with luiscolontech.com) on warm grays (`#0a0908`, `#1a1816`), Inter for body text.

The circle mark is the tab icon (`favicon.svg`, `favicon.ico`) and the phone home screen icon (`apple-touch-icon.png`). The tab version is a simpler drawing with fewer bars, so it stays clear at 16 pixels.

## Links

- 🎵 [Mixcloud](https://www.mixcloud.com/audioheavymusic/)
- 📺 [YouTube](https://www.youtube.com/@audioheavy)
- 💼 [LinkedIn: Luis Eduardo Colon](https://www.linkedin.com/in/elecee)
- 🐙 [GitHub](https://github.com/luiseduardocolon)

## License

MIT
