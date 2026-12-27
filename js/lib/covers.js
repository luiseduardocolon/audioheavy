/**
 * Show covers. Copies live in assets/covers, made by tools/covers.py.
 * data/covers.json holds each one's average color and the point that a
 * close-up moves toward, in percent from the left and top.
 */
import { el } from "./dom.js";

/** The picture for one show, or null when it has no cover yet. */
export function coverImage(covers, slug, size, attrs = {}) {
  const cover = covers[slug];
  if (!cover) return null;
  return el("img", {
    src: new URL(`../../assets/covers/${slug}-${size}.webp`, import.meta.url),
    alt: "",
    width: size,
    height: size,
    decoding: "async",
    style: `--x: ${cover.focus[0]}%; --y: ${cover.focus[1]}%; background-color: ${cover.color}`,
    ...attrs,
  });
}
