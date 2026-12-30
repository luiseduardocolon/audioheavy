/**
 * Show page: show/?s=<slug>, with &t=<seconds> to point at a track.
 * It has the full track list, and Mixcloud doesn't approve one next to its
 * embedded player. So it links to Mixcloud, and never embeds it.
 */
import { drawMap } from "./setmap.js";
import { YouTube } from "./youtube.js";
import { coverImage } from "./lib/covers.js";
import { $, el, load } from "./lib/dom.js";
import { formatDuration } from "./lib/matcher.js";
import {
  artistIndex, artistsOf, clock, inKey, listed, sameLength, setTempos, splitName, startsFor, trackAt,
} from "./lib/tracks.js";

const query = new URLSearchParams(location.search);

const MAP_NOTE =
  "Each bar is a track. Its row is its key on the Camelot wheel, and orange joins are changes that stay in key. The line on top is tempo, in BPM.";

function facts(mix, tempos) {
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
function trackName(track, known) {
  const { title, credit } = splitName(track.name);
  const artists = artistsOf(credit, known).flatMap((a) => [
    a.before, el("a", { href: `../artists/?a=${encodeURIComponent(a.slug)}` }, a.name),
  ]);
  return [
    el("span", { class: "track__title" }, title ?? "Unnamed track"),
    artists.length ? el("span", { class: "track__artist" }, ...artists) : null,
  ];
}

function keySummary(tracks) {
  const changes = tracks.slice(1).map((t, i) => inKey(tracks[i].key, t.key)).filter((v) => v != null);
  return `${changes.filter(Boolean).length} of ${changes.length} changes are in key.`;
}

/** Tempo and key, the last two cells of a row. */
function numbers(track, before, tempo) {
  const fits = before ? inKey(before.key, track.key) : null;
  return [
    el("span", { class: "track__bpm" }, tempo ? `${Math.round(tempo)}` : ""),
    el("span", { class: fits ? "track__key track__key--in" : "track__key", title: fits ? "In key with the track before" : null }, track.key ?? ""),
  ];
}

/** The cover drifts while the show plays and holds still when it pauses. */
function moveCover() {
  let last = null;
  let timer = 0;
  return (position) => {
    if (position == null || position === last) return;
    last = position;
    $("cover").classList.add("is-moving");
    clearTimeout(timer);
    timer = setTimeout(() => $("cover").classList.remove("is-moving"), 2500);
  };
}

function render(mix, show, playback, known, covers) {
  const tracks = show?.tracks ?? [];
  const starts = startsFor(show, playback);
  const tempos = setTempos(tracks);
  // A copy as long as the Mixcloud audio shares its start times, so tracks can start it.
  const copy = playback?.youtube;
  const playable = Boolean(copy && starts && sameLength(mix, playback));
  const copyUrl = `https://www.youtube.com/watch?v=${copy}`;
  const from = Number(query.get("t"));
  const asked = starts && from > 0 ? trackAt(starts, from) : -1;
  let video = null;
  let map = null;
  let on = -1;

  const drift = moveCover();
  const say = (...text) => $("message").replaceChildren(...text);

  async function play(seconds) {
    say();
    video ??= new YouTube($("embed"), {
      youtube: copy,
      title: mix.title,
      onProgress: (position) => {
        drift(position);
        if (playable) progress(position);
      },
      onError: () => say("YouTube can't play this one here. ", el("a", { href: copyUrl }, "Open it on YouTube"), "."),
    });
    $("embed").classList.add("show__embed--video");
    $("play").hidden = true;
    try {
      await video.playFrom(seconds);
    } catch {
      say("The video didn't respond. Press play in it, then pick the track again.");
    }
  }
  const pick = playable ? (i) => play(starts[i]) : null;

  const rows = tracks.map((track, i) => {
    const time = starts ? clock(starts[i]) : String(i + 1);
    return el(
      "li",
      {
        class: playable ? "track track--clickable" : "track",
        onpointerenter: () => point(i),
        onpointerleave: () => point(null),
        onclick: (e) => !e.target.closest("a, button") && !String(getSelection()) && pick?.(i),
      },
      playable
        ? el("button", { class: "track__time", type: "button", "aria-label": `Play track ${i + 1} from ${time}`, onclick: () => pick(i) }, time)
        : el("span", { class: "track__time" }, time),
      el("span", { class: "track__name" }, ...trackName(track, known)),
      ...numbers(track, tracks[i - 1], tempos[i]),
    );
  });

  function describe(i) {
    const t = tracks[i];
    const { title, credit } = splitName(t.name);
    const what = [title ?? "Unnamed track", credit].filter(Boolean).join(" by ");
    const data = [tempos[i] && `${Math.round(tempos[i])} BPM`, t.key, t.energy && `energy ${t.energy}`];
    // Numbers first: if a long name runs out of room, only its end is lost.
    return `${[starts && clock(starts[i]), ...data].filter(Boolean).join(", ")}: ${what}`;
  }

  const summary = keySummary(tracks);

  function point(i) {
    map?.point(i);
    rows.forEach((row, n) => row.classList.toggle("is-pointed", n === i));
    $("readout").textContent = i == null ? (on >= 0 ? describe(on) : summary) : describe(i);
  }

  function progress(position) {
    const now = trackAt(starts, position);
    map?.playing(now, position);
    if (now === on) return;
    on = now;
    rows.forEach((row, i) => {
      row.classList.toggle("is-playing", i === on);
      if (i === on) row.setAttribute("aria-current", "true");
      else row.removeAttribute("aria-current");
    });
    point(null);
  }

  document.title = `${mix.title} | AudioHeavy`;
  $("title").textContent = mix.title;
  $("facts").replaceChildren(...facts(mix, tempos));
  $("mixcloud-link").href = mix.mixcloud_url;
  const cover = coverImage(covers, mix.slug, 900, { alt: `Cover of ${mix.title}` });
  if (cover) {
    $("cover").append(cover);
    $("cover").hidden = false;
  }
  $("tracks").replaceChildren(...rows);
  rows[asked]?.classList.add("is-asked");
  $("tracks-note").textContent = !tracks.length
    ? "This show doesn't have a track list yet."
    : `${tracks.length} tracks, in the order played.${playable ? " Pick one to play the YouTube copy from there." : ""}`;

  if (copy) {
    $("play").hidden = false;
    if (playable && asked >= 0) $("play").textContent = `Play from ${clock(starts[asked])} on YouTube`;
    $("play").addEventListener("click", () => play(playable && asked >= 0 ? starts[asked] : 0));
    $("youtube-link").hidden = false;
    $("youtube-link").href = copyUrl;
  }
  $("links").hidden = false;
  $("show").hidden = false;

  if (tracks.filter((t) => t.key).length >= 3) {
    $("map-section").hidden = false;
    $("map-note").textContent = MAP_NOTE;
    const draw = () => {
      map = drawMap($("map"), {
        show, starts, duration: mix.duration_seconds, onPick: pick, onPoint: point,
        label: `Tempo and key across ${tracks.length} tracks. ${summary} The track list has the same numbers.`,
      });
    };
    let width = 0;
    new ResizeObserver(([entry]) => {
      const now = Math.round(entry.contentRect.width);
      if (now !== width) {
        width = now;
        draw();
      }
    }).observe($("map"));
    point(null);
  }
}

async function init() {
  const slug = query.get("s");
  try {
    const [catalog, lists, playback, covers] = await Promise.all(
      ["mixes.json", "tracklists.json", "playback.json"].map(load).concat(load("covers.json").catch(() => ({}))),
    );
    const mix = catalog.mixes.find((m) => m.slug === slug);
    if (!mix) {
      $("title").textContent = "Show not found";
      $("lead").replaceChildren("Nothing here goes by that name. ", el("a", { href: "../#archive-title" }, "See every mix"), ".");
      return;
    }
    render(mix, lists.shows[slug], playback.shows[slug], artistIndex(listed(catalog.mixes, lists.shows)).known, covers);
  } catch (err) {
    $("title").textContent = "This show didn't load";
    $("lead").replaceChildren("Reload the page, or listen on ", el("a", { href: "https://www.mixcloud.com/audioheavymusic/" }, "Mixcloud"), ".");
    console.error(err);
  }
}

init();
