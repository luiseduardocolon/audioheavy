# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.28", "pillow>=11"]
# ///
"""Copy each show's cover from Mixcloud, at the two sizes the site uses.

    uv run tools/covers.py          only shows that have no cover yet
    uv run tools/covers.py --all    every show, for covers that changed

Writes assets/covers/<slug>-480.webp and -900.webp, and data/covers.json with
the average color (shown while a cover loads) and the point that close-ups
move toward: the busiest part of the picture. A point set by hand there stays.
"""

import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "covers"
INDEX = ROOT / "data" / "covers.json"
FIRST = "https://api.mixcloud.com/audioheavymusic/cloudcasts/?limit=100"
SIZES = {480: 76, 900: 74}  # pixels: WebP quality


def key(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1].casefold()


def pictures(client: httpx.Client) -> dict[str, str]:
    """Largest picture address for every public show, by the end of its address."""
    found, url = {}, FIRST
    while url:
        page = client.get(url).raise_for_status().json()
        for show in page["data"]:
            pics = show.get("pictures") or {}
            if best := pics.get("1024wx1024h") or pics.get("extra_large"):
                found[key(show["url"])] = best
        url = page.get("paging", {}).get("next")
    return found


def focus(image: Image.Image) -> list[int]:
    """The busiest area, in percent from the left and top, kept off the edges."""
    edges = image.convert("L").resize((240, 240)).filter(ImageFilter.FIND_EDGES).crop((3, 3, 237, 237))
    grid = edges.resize((9, 9), Image.Resampling.BOX).filter(ImageFilter.BoxBlur(1))
    cells = [(grid.getpixel((x, y)), x, y) for x in range(1, 8) for y in range(1, 8)]
    _, x, y = max(cells)
    return [round((x + 0.5) / 9 * 100), round((y + 0.5) / 9 * 100)]


def save(client: httpx.Client, slug: str, url: str) -> dict:
    image = Image.open(io.BytesIO(client.get(url).raise_for_status().content)).convert("RGB")
    side = min(image.size)
    left, top = (image.width - side) // 2, (image.height - side) // 2
    image = image.crop((left, top, left + side, top + side))
    for size, quality in SIZES.items():
        copy = image.resize((size, size), Image.Resampling.LANCZOS)
        copy.save(OUT / f"{slug}-{size}.webp", quality=quality, method=6)
    r, g, b = image.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return {"color": f"#{r:02x}{g:02x}{b:02x}", "focus": focus(image)}


def main() -> int:
    everything = "--all" in sys.argv[1:]
    mixes = json.loads((ROOT / "data" / "mixes.json").read_text())["mixes"]
    index = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = [m for m in mixes if everything or m["slug"] not in index]
    if not wanted:
        print("Every show has its cover.")
        return 0
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        found = pictures(client)
        jobs = {m["slug"]: found.get(key(m["mixcloud_url"])) for m in wanted}
        missing = [slug for slug, url in jobs.items() if not url]
        with ThreadPoolExecutor(6) as pool:
            futures = {s: pool.submit(save, client, s, u) for s, u in jobs.items() if u}
        for slug, future in futures.items():
            new = future.result()
            index[slug] = new | ({"focus": index[slug]["focus"]} if slug in index else {})
    order = [m["slug"] for m in mixes if m["slug"] in index]
    rows = ",\n".join(f'  "{s}": {json.dumps(index[s])}' for s in order)
    INDEX.write_text("{\n" + rows + "\n}\n")
    print(f"{len(futures)} covers saved." + (f" None on Mixcloud for: {', '.join(missing)}" if missing else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
