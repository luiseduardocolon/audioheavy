import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  allGenres, compatibleKeys, formatDuration, matches, rank, widgetUrl, VIBES,
} from "../js/lib/matcher.js";

const mixes = [
  { slug: "a", genres: ["tropical house", "afro house"], bpm_min: 118, bpm_max: 122, camelot_keys: ["8A"], episode: 130 },
  { slug: "b", genres: ["deep house"], bpm_min: null, bpm_max: null, camelot_keys: [], episode: null },
  { slug: "c", genres: ["tropical house"], bpm_min: 124, bpm_max: 126, camelot_keys: ["9A"], episode: 131 },
];

test("compatibleKeys wraps the Camelot wheel", () => {
  assert.deepEqual(compatibleKeys("8A"), ["8A", "8B", "9A", "7A"]);
  assert.deepEqual(compatibleKeys("12b"), ["12B", "12A", "1B", "11B"]);
  assert.deepEqual(compatibleKeys("1A"), ["1A", "1B", "2A", "12A"]);
  assert.deepEqual(compatibleKeys("13A"), []);
});

test("unknown BPM never matches a BPM filter", () => {
  assert.equal(matches(mixes[1], { bpmMin: 100 }), false);
  assert.equal(matches(mixes[1], {}), true);
});

test("BPM ranges overlap", () => {
  assert.equal(matches(mixes[0], { bpmMin: 120, bpmMax: 124 }), true);
  assert.equal(matches(mixes[0], { bpmMin: 123 }), false);
});

test("harmonic key matching includes neighbours", () => {
  assert.equal(matches(mixes[2], { key: "8A" }), false);
  assert.equal(matches(mixes[2], { key: "8A", harmonic: true }), true);
});

test("rank puts more genre matches first, then newest episode", () => {
  const out = rank(mixes, { genres: ["tropical house", "afro house"] }).map((m) => m.slug);
  assert.deepEqual(out, ["a", "c"]);
  assert.deepEqual(rank(mixes, {}).map((m) => m.slug), ["c", "a", "b"]);
});

test("helpers", () => {
  assert.equal(formatDuration(1976), "32:56");
  assert.equal(formatDuration(3766), "1:02:46");
  assert.deepEqual(allGenres(mixes), ["afro house", "deep house", "tropical house"]);
  assert.equal(
    widgetUrl("https://www.mixcloud.com/audioheavymusic/ventana/"),
    "https://player-widget.mixcloud.com/widget/iframe/?hide_cover=1&autoplay=0&feed=%2Faudioheavymusic%2Fventana%2F",
  );
});

test("every vibe maps to genres used in the real catalog", () => {
  const catalog = JSON.parse(readFileSync(new URL("../data/mixes.json", import.meta.url)));
  const used = new Set(allGenres(catalog.mixes));
  for (const [id, vibe] of Object.entries(VIBES)) {
    assert.ok(vibe.genres.some((g) => used.has(g)), `${id} matches no mix`);
    assert.ok(rank(catalog.mixes, { genres: vibe.genres }).length > 0, `${id} returns nothing`);
  }
});
