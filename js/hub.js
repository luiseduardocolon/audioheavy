/**
 * AudioHeavy set hub: loads data/mixes.json, renders the featured player,
 * the archive and the Vibe / BPM Matcher. No backend, no tracking.
 */
import { VIBES, formatDuration, rank, widgetUrl } from "./lib/matcher.js";

const $ = (id) => document.getElementById(id);
const state = { mixes: [], vibe: null };

const CAMELOT_KEYS = Array.from({ length: 12 }, (_, i) => [`${i + 1}A`, `${i + 1}B`]).flat();

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("data-")) node.setAttribute(k, v);
    else node[k] = v;
  }
  for (const child of children) {
    if (child != null) node.append(child);
  }
  return node;
}

const showUrl = (mix) => `show/?s=${mix.slug}`;

function play(mix) {
  $("player").src = widgetUrl(mix.mixcloud_url);
  $("player").title = `AudioHeavy: ${mix.title}`;
  $("now-playing-title").textContent = mix.title;
  $("player-link").href = mix.mixcloud_url;
  $("show-link").href = showUrl(mix);
}

function card(mix) {
  const meta = [formatDuration(mix.duration_seconds), mix.published].filter(Boolean).join(" · ");
  const bpm = mix.bpm_min ? `${mix.bpm_min}–${mix.bpm_max} BPM` : null;
  const keys = mix.camelot_keys?.length ? mix.camelot_keys.join(" ") : null;
  const button = el("button", { class: "card__play", type: "button" }, "Play");
  button.addEventListener("click", () => {
    play(mix);
    $("player").scrollIntoView({ behavior: "smooth", block: "center" });
  });
  return el(
    "li",
    { class: "card" },
    el("h3", { class: "card__title" }, el("a", { href: showUrl(mix) }, mix.title)),
    meta ? el("p", { class: "card__meta" }, meta) : null,
    el(
      "ul",
      { class: "card__tags" },
      ...mix.genres.map((g) => el("li", { class: "tag" }, g)),
      bpm ? el("li", { class: "tag tag--data" }, bpm) : null,
      keys ? el("li", { class: "tag tag--data" }, keys) : null,
    ),
    el(
      "div",
      { class: "card__actions" },
      button,
      el("a", { href: showUrl(mix) }, "Track list"),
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
  $("archive").replaceChildren(...results.map(card));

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
    const b = el("button", { class: "chip", type: "button", "data-vibe": id }, vibe.label);
    b.setAttribute("aria-pressed", "false");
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
    const resp = await fetch("data/mixes.json", { cache: "no-cache" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    state.mixes = data.mixes;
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
