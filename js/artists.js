/** Artist pages: artists/ lists them, artists/?a=<slug> shows one. */
import { TRACK_NAMES } from "./config.js";
import { $, el, load } from "./lib/dom.js";
import { artistIndex, clock, listed, slugify, splitName, startsFor } from "./lib/tracks.js";

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const year = (mix) => mix.published?.slice(0, 4) ?? "";

function index(list) {
  const regulars = list.filter((a) => a.shows > 1);
  const draw = () => {
    const wanted = slugify($("search").value);
    const found = wanted ? list.filter((a) => a.slug.includes(wanted)) : regulars;
    $("count").textContent = wanted
      ? `${plural(found.length, "artist")} match${found.length === 1 ? "es" : ""}`
      : plural(found.length, "artist");
    $("names").replaceChildren(
      ...found.slice(0, 500).map((a) =>
        el("li", {}, el("a", { href: `./?a=${encodeURIComponent(a.slug)}` }, a.name), el("span", {}, plural(a.shows, "show"))),
      ),
    );
  };
  $("search").addEventListener("input", draw);
  $("index").hidden = false;
  draw();
}

function one(artist, mixes, lists, playback) {
  document.title = `${artist.name} | AudioHeavy`;
  $("title").textContent = artist.name;
  $("lead").textContent = `In ${plural(artist.shows, "AudioHeavy show")}.`;
  const items = mixes
    .map((mix) => ({ mix, on: artist.appearances.filter((a) => a.show === mix.slug) }))
    .filter(({ on }) => on.length);
  $("shows").replaceChildren(
    ...items.map(({ mix, on }) => {
      const show = lists[mix.slug];
      const starts = startsFor(show, playback[mix.slug]);
      const link = `../show/?s=${mix.slug}`;
      const tracks = on.map(({ index: i, remix }) => {
        const { title, credit } = splitName(show.tracks[i].name);
        return el(
          "li",
          {},
          el("a", { href: starts ? `${link}&t=${starts[i]}` : link }, title),
          el("span", {}, [remix && credit ? `by ${credit}` : null, starts ? `at ${clock(starts[i])}` : null].filter(Boolean).join(", ")),
        );
      });
      return el(
        "li",
        { class: "shows__item" },
        el("span", { class: "shows__year" }, year(mix)),
        el("div", {},
          el("h2", { class: "shows__title" }, el("a", { href: link }, mix.title)),
          TRACK_NAMES === "full" ? el("ul", { class: "shows__tracks" }, ...tracks) : null,
        ),
      );
    }),
  );
  $("artist").hidden = false;
}

async function init() {
  try {
    const [catalog, tracklists, playback] = await Promise.all(
      ["mixes.json", "tracklists.json", "playback.json"].map(load),
    );
    const lists = listed(catalog.mixes, tracklists.shows);
    const { list } = artistIndex(lists);
    const slug = new URLSearchParams(location.search).get("a");
    const artist = list.find((a) => a.slug === slug);
    if (artist) return one(artist, catalog.mixes, lists, playback.shows);
    if (slug) $("lead").textContent = "That artist isn't in a listed show. Search for another one.";
    index(list);
  } catch (err) {
    $("lead").textContent = "The artist list didn't load. Reload the page to try again.";
    console.error(err);
  }
}

init();
