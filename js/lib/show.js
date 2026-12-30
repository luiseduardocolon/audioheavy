/** What the show page and the track list page both draw. */
import { formatDuration } from "./matcher.js";
import { el } from "./dom.js";
import { artistsOf, inKey, splitName } from "./tracks.js";

export const MAP_NOTE =
  "Each bar is a track. Its row is its key on the Camelot wheel, and orange joins are changes that stay in key. The line on top is tempo, in BPM.";

export function facts(mix, tempos) {
  const known = tempos.filter(Boolean).map(Math.round);
  const range = known.length
    ? [...new Set([Math.min(...known), Math.max(...known)])].join(" to ")
    : null;
  const rows = [
    ["Published", mix.published && new Date(`${mix.published}T12:00`).toLocaleDateString("en-US", { dateStyle: "long" })],
    ["Length", formatDuration(mix.duration_seconds)],
    ["Tempo", range && `${range} BPM`],
    ["Energy", mix.energy && `${mix.energy} of 10`],
    ["Style", mix.genres?.filter((g) => g !== "untagged").join(", ")],
  ];
  return rows.filter(([, v]) => v).map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v)));
}

/** A track's title, then its artists as links to their pages. */
export function trackName(track, known) {
  const { title, credit } = splitName(track.name);
  const artists = artistsOf(credit, known).flatMap((a) => [
    a.before, el("a", { href: `../artists/?a=${encodeURIComponent(a.slug)}` }, a.name),
  ]);
  return [
    el("span", { class: "track__title" }, title ?? "Unnamed track"),
    artists.length ? el("span", { class: "track__artist" }, ...artists) : null,
  ];
}

export function keySummary(tracks) {
  const changes = tracks.slice(1).map((t, i) => inKey(tracks[i].key, t.key)).filter((v) => v != null);
  return `${changes.filter(Boolean).length} of ${changes.length} changes are in key.`;
}

/** Tempo and key, the last two cells of a row. */
export function numbers(track, before, tempo) {
  const fits = before ? inKey(before.key, track.key) : null;
  return [
    el("span", { class: "track__bpm" }, tempo ? `${Math.round(tempo)}` : ""),
    el("span", { class: fits ? "track__key track__key--in" : "track__key", title: fits ? "In key with the track before" : null }, track.key ?? ""),
  ];
}
