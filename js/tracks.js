/**
 * Track list page: tracks/?s=<slug>. The whole list, up front.
 * Never embed a player here. Mixcloud doesn't approve a full list next to its
 * player, so listening happens on the show page.
 */
import { drawMap } from "./setmap.js";
import { coverImage } from "./lib/covers.js";
import { $, el, load } from "./lib/dom.js";
import { MAP_NOTE, facts, keySummary, numbers, trackName } from "./lib/show.js";
import { artistIndex, clock, listed, setTempos, startsFor } from "./lib/tracks.js";

const slug = new URLSearchParams(location.search).get("s");

function render(mix, show, playback, known, covers) {
  const tracks = show?.tracks ?? [];
  const starts = startsFor(show, playback);
  const tempos = setTempos(tracks);
  const showUrl = `../show/?s=${mix.slug}`;
  let map = null;

  const point = (i) => {
    map?.point(i);
    rows.forEach((row, n) => row.classList.toggle("is-pointed", n === i));
  };
  const rows = tracks.map((track, i) =>
    el(
      "li",
      { class: "track", onpointerenter: () => point(i), onpointerleave: () => point(null) },
      starts
        ? el("a", { class: "track__time", href: `${showUrl}&t=${starts[i]}`, "aria-label": `Listen from ${clock(starts[i])}` }, clock(starts[i]))
        : el("span", { class: "track__time" }, String(i + 1)),
      el("span", { class: "track__name" }, ...trackName(track, known)),
      ...numbers(track, tracks[i - 1], tempos[i]),
    ),
  );

  document.title = `${mix.title} track list | AudioHeavy`;
  $("title").textContent = mix.title;
  $("facts").replaceChildren(...facts(mix, tempos));
  $("show-link").href = showUrl;
  $("mixcloud-link").href = mix.mixcloud_url;
  $("links").hidden = false;
  const cover = coverImage(covers, mix.slug, 900, { alt: `Cover of ${mix.title}` });
  if (cover) {
    $("cover").append(cover);
    $("cover").hidden = false;
  }
  $("tracks").replaceChildren(...rows);
  $("tracks-note").textContent = !tracks.length
    ? "This show doesn't have a track list yet."
    : `${tracks.length} tracks, in the order played.${starts ? " A time opens the show at that track." : ""}`;
  $("show").hidden = false;

  if (tracks.filter((t) => t.key).length < 3) return;
  $("map-section").hidden = false;
  $("map-note").textContent = MAP_NOTE;
  const summary = keySummary(tracks);
  $("readout").textContent = summary;
  let width = 0;
  new ResizeObserver(([entry]) => {
    const now = Math.round(entry.contentRect.width);
    if (now === width) return;
    width = now;
    map = drawMap($("map"), {
      show, starts, duration: mix.duration_seconds, onPoint: point,
      onPick: (i) => starts && location.assign(`${showUrl}&t=${starts[i]}`),
      label: `Tempo and key across ${tracks.length} tracks. ${summary} The track list has the same numbers.`,
    });
  }).observe($("map"));
}

async function init() {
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
    $("title").textContent = "This track list didn't load";
    $("lead").textContent = "Reload the page to try again.";
    console.error(err);
  }
}

init();
