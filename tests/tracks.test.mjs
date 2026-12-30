import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  artistIndex, artistsOf, clock, inKey, isRevealed, knownArtists, listed, remixersOf, sameLength, setTempos,
  slugify, splitName, startsFor, trackAt, wheelCut,
} from "../js/lib/tracks.js";

const read = (name) => JSON.parse(readFileSync(new URL(`../data/${name}`, import.meta.url), "utf8"));

test("a name splits at its last dash", () => {
  assert.deepEqual(splitName("I/Y - Live - Lane 8"), { title: "I/Y - Live", credit: "Lane 8" });
  assert.deepEqual(splitName("Aero"), { title: "Aero", credit: null });
  assert.deepEqual(splitName("Bang - Avicii (Modd Remix)"), { title: "Bang (Modd Remix)", credit: "Avicii" });
  assert.deepEqual(splitName("Taxi - Trace (UZ)"), { title: "Taxi", credit: "Trace (UZ)" });
  assert.deepEqual(splitName(null), { title: null, credit: null });
});

test("accents and dollar signs don't make a second artist", () => {
  assert.equal(slugify("Tiësto"), slugify("Tiesto"));
  assert.equal(slugify("A$AP Rocky"), "asap-rocky");
  assert.equal(slugify("Dj João & Ño"), "dj-joao-no");
});

test("an act with & in its name stays whole, a collaboration splits", () => {
  const known = knownArtists([
    "Sun - Lane 8", "Moon - Above & Beyond", "Star - Lane 8 & Jyll", "Sky - Block & Crown",
    "Sea - Block & Crown & Tarrant",
  ]);
  const names = (credit) => artistsOf(credit, known).map((a) => a.name);
  assert.deepEqual(names("Above & Beyond ft Zoë Johnston"), ["Above & Beyond", "Zoë Johnston"]);
  assert.deepEqual(names("Lane 8 & Jyll"), ["Lane 8", "Jyll"]);
  assert.deepEqual(names("Block & Crown & Tarrant"), ["Block & Crown", "Tarrant"]);
  assert.deepEqual(names("Kyau & Albert"), ["Kyau & Albert"]);
  assert.deepEqual(names("GAWP, IDA fLO, & Syncia"), ["GAWP", "IDA fLO", "Syncia"]);
});

test("the pieces of a credit join back into the credit", () => {
  const credit = "Le Youth, Lane 8 & Jyll ft Someone vs DJ X";
  const known = knownArtists(["a - Lane 8", "b - Jyll"]);
  assert.equal(artistsOf(credit, known).map((a) => a.before + a.name).join(""), credit);
});

test("a remixer counts only when the name is known", () => {
  const known = new Set(["solomun"]);
  assert.deepEqual(remixersOf("One More (Solomun Extended Remix)", known).map((a) => a.slug), ["solomun"]);
  assert.deepEqual(remixersOf("One More (Extended Mix)", known), []);
  const two = new Set(["hawk", "inndrive"]);
  assert.deepEqual(remixersOf("Paz (Hawk. & Inndrive Remix)", two).map((a) => a.name), ["Hawk.", "Inndrive"]);
});

test("artistIndex counts shows, not tracks", () => {
  const show = (...names) => ({ tracks: names.map((name) => ({ name })) });
  const { list } = artistIndex({ a: show("x - Yotto", "y - Yotto"), b: show("z (Yotto Remix) - Grum"), c: show(null) });
  const yotto = list.find((a) => a.slug === "yotto");
  assert.equal(yotto.shows, 2);
  assert.deepEqual(yotto.appearances.at(-1), { show: "b", index: 0, remix: true });
});

test("start times that don't line up with the tracks are not used", () => {
  const show = { tracks: [{}, {}] };
  assert.deepEqual(startsFor(show, { starts: [0, 200] }), [0, 200]);
  assert.equal(startsFor(show, { starts: [0] }), null);
  assert.equal(startsFor(show, { starts: [200, 100] }), null);
  assert.equal(startsFor(show, { starts: null }), null);
  assert.equal(startsFor(undefined, undefined), null);
});

test("a trimmed YouTube copy is told apart from a full one", () => {
  assert.equal(sameLength({ duration_seconds: 3595 }, { youtube_seconds: 3596 }), true);
  assert.equal(sameLength({ duration_seconds: 3595 }, { youtube_seconds: 3351 }), false);
  assert.equal(sameLength({ duration_seconds: null }, { youtube_seconds: 3351 }), false);
});

test("trackAt finds the track on air", () => {
  assert.equal(trackAt([39, 100], 10), -1);
  assert.equal(trackAt([0, 100, 200], 100), 1);
  assert.equal(trackAt([0, 100, 200], 999), 2);
});

test("as-played names wait for the player", () => {
  assert.equal(isRevealed("full", 5, -1), true);
  assert.equal(isRevealed("as-played", 1, 0), false);
  assert.equal(isRevealed("as-played", 1, 1), true);
});

test("tempos counted by halves land on the set's scale", () => {
  assert.deepEqual(setTempos([{ bpm: 124 }, { bpm: 62 }, { bpm: 126 }, { bpm: null }]), [124, 124, 126, null]);
});

test("keys: neighbours are in key, and the wheel is cut where the set crosses least", () => {
  assert.equal(inKey("12A", "1A"), true);
  assert.equal(inKey("12A", "3A"), false);
  assert.equal(inKey(null, "3A"), null);
  assert.equal(wheelCut(["11A", "12A", "1A", "2A"]) > 2, true);
});

test("clock", () => {
  assert.equal(clock(247), "4:07");
  assert.equal(clock(3847), "1:04:07");
});

test("the data files line up", () => {
  const { shows } = read("tracklists.json");
  const playback = read("playback.json").shows;
  const ids = new Set();
  for (const [slug, p] of Object.entries(playback)) {
    if (p.starts) assert.ok(startsFor(shows[slug], p), `${slug}: start times don't match its tracks`);
    if (p.youtube) {
      assert.match(p.youtube, /^[\w-]{11}$/);
      assert.ok(!ids.has(p.youtube), `${slug}: video used twice`);
      ids.add(p.youtube);
    }
  }
  const catalog = read("mixes.json").mixes;
  assert.ok(Object.keys(listed(catalog, shows)).length > 0);
});

test("every Mixcloud frame may use DRM and start on a click", () => {
  const text = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
  const home = /<iframe[^>]*player-widget\.mixcloud\.com[^>]*>/.exec(text("index.html"))[0];
  const show = /class: "show__mixcloud"[\s\S]*?allow: "([^"]*)"/.exec(text("js/player.js"))[1];
  for (const allow of [/allow="([^"]*)"/.exec(home)[1], show]) {
    assert.match(allow, /\bencrypted-media\b/);
    assert.match(allow, /\bautoplay\b/);
  }
});

test("the full track list page never embeds a player", () => {
  const page = readFileSync(new URL("../tracks/index.html", import.meta.url), "utf8");
  const code = readFileSync(new URL("../js/tracks.js", import.meta.url), "utf8");
  assert.doesNotMatch(page + code, /<iframe|player\.js|widgetUrl|id="embed"/);
});
