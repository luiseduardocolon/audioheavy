/**
 * AudioHeavy set hub: loads data/mixes.json, renders the featured player,
 * the banner, the wall of covers and the Vibe / BPM Matcher. No backend, no tracking.
 */
import { startBanner } from "./banner.js";
import { coverImage } from "./lib/covers.js";
import { $, el, load, svg } from "./lib/dom.js";
import { VIBES, formatDuration, rank, widgetUrl } from "./lib/matcher.js";

const state = { mixes: [], covers: {}, vibe: null };

const CAMELOT_KEYS = Array.from({ length: 12 }, (_, i) => [`${i + 1}A`, `${i + 1}B`]).flat();

const showUrl = (mix) => `show/?s=${mix.slug}`;

function play(mix) {
  $("player").src = widgetUrl(mix.mixcloud_url);
  $("player").title = `AudioHeavy: ${mix.title}`;
  $("now-playing-title").textContent = mix.title;
  $("player-link").href = mix.mixcloud_url;
  $("show-link").href = showUrl(mix);
}

/** One tile per show, made once, so filtering doesn't load its picture again. */
const tiles = new Map();

function tile(mix) {
  if (!tiles.has(mix.slug)) tiles.set(mix.slug, makeTile(mix));
  return tiles.get(mix.slug);
}

function makeTile(mix) {
  const bpm = mix.bpm_min ? `${mix.bpm_min}–${mix.bpm_max} BPM` : null;
  const listen = () => {
    play(mix);
    $("player").scrollIntoView({ behavior: "smooth", block: "center" });
  };
  return el(
    "li",
    { class: "wall__item" },
    el("div", { class: "wall__art" }, coverImage(state.covers, mix.slug, 480, { loading: "lazy" })),
    el("h3", { class: "wall__title" }, el("a", { href: showUrl(mix) }, mix.title)),
    el("p", { class: "wall__meta" }, ...[formatDuration(mix.duration_seconds), bpm].filter(Boolean).map((v) => el("span", {}, v))),
    el(
      "button",
      { class: "wall__play", type: "button", "aria-label": `Play ${mix.title}`, onclick: listen },
      svg("svg", { viewBox: "0 0 24 24", width: 20, height: 20, "aria-hidden": "true" }, svg("path", { d: "M8 5v14l11-7z", fill: "currentColor" })),
    ),
  );
}

function criteria() {
  const num = (id) => {
    const v = $(id).value.trim();
    return v === "" ? null : Number(v);
  };
  return {
    genres: state.vibe ? VIBES[state.vibe].genres : [],
    bpmMin: num("bpm-min"),
    bpmMax: num("bpm-max"),
    key: $("key").value || null,
    harmonic: $("harmonic").checked,
  };
}

function render() {
  const c = criteria();
  const results = rank(state.mixes, c);
  $("archive").replaceChildren(...results.map(tile));

  const withBpm = state.mixes.filter((m) => m.bpm_min != null).length;
  const usesData = c.bpmMin != null || c.bpmMax != null || c.key;
  let status = `${results.length} of ${state.mixes.length} mixes`;
  if (usesData && withBpm < state.mixes.length) {
    status += `. BPM and key data cover ${withBpm} of ${state.mixes.length} mixes so far.`;
  }
  $("matcher-status").textContent = status;
}

function buildControls() {
  const vibes = $("vibes");
  for (const [id, vibe] of Object.entries(VIBES)) {
    const b = el("button", { class: "chip", type: "button", "data-vibe": id, "aria-pressed": "false" }, vibe.label);
    b.addEventListener("click", () => {
      state.vibe = state.vibe === id ? null : id;
      for (const chip of vibes.querySelectorAll(".chip")) {
        chip.setAttribute("aria-pressed", String(chip.dataset.vibe === state.vibe));
      }
      render();
    });
    vibes.append(b);
  }
  const select = $("key");
  for (const k of CAMELOT_KEYS) select.append(el("option", { value: k }, k));
  for (const id of ["bpm-min", "bpm-max", "key", "harmonic"]) {
    $(id).addEventListener("input", render);
  }
  $("reset").addEventListener("click", () => {
    state.vibe = null;
    $("bpm-min").value = "";
    $("bpm-max").value = "";
    $("key").value = "";
    $("harmonic").checked = true;
    for (const chip of vibes.querySelectorAll(".chip")) chip.setAttribute("aria-pressed", "false");
    render();
  });
}

async function init() {
  try {
    // The page still works if the covers don't load.
    const [data, covers] = await Promise.all([load("mixes.json"), load("covers.json").catch(() => ({}))]);
    state.mixes = data.mixes;
    state.covers = covers;
    startBanner(state.mixes, covers);
    const featured = state.mixes.find((m) => m.featured) ?? state.mixes[0];
    if (featured) play(featured);
    buildControls();
    render();
  } catch (err) {
    $("matcher-status").textContent = "The mix archive couldn't load. All mixes are on Mixcloud.";
    console.error(err);
  }
}

init();
