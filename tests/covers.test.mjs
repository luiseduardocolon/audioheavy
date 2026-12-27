import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { BANNER } from "../js/config.js";

const file = (path) => new URL(`../${path}`, import.meta.url);
const covers = JSON.parse(readFileSync(file("data/covers.json"), "utf8"));

test("every cover has both sizes, a color and a focus point inside the picture", () => {
  for (const [slug, { color, focus }] of Object.entries(covers)) {
    for (const size of [480, 900]) assert.ok(existsSync(file(`assets/covers/${slug}-${size}.webp`)), `${slug} ${size}`);
    assert.match(color, /^#[0-9a-f]{6}$/, slug);
    assert.ok(focus.length === 2 && focus.every((n) => n >= 0 && n <= 100), slug);
  }
});

test("the banner only names shows that have a cover", () => {
  assert.deepEqual(BANNER.filter((slug) => !covers[slug]), []);
});
