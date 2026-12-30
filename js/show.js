/** Show page: show/?s=<slug>, with &t=<seconds> to start at a track. */
import { TRACK_NAMES } from "./config.js";
import { Player } from "./player.js";
import { drawMap } from "./setmap.js";
import { formatDuration } from "./lib/matcher.js";
import { coverImage } from "./lib/covers.js";
import { $, el, load } from "./lib/dom.js";
import {
  artistIndex, artistsOf, clock, inKey, isRevealed, listed, sameLength, setTempos, splitName, startsFor, trackAt,
} from "./lib/tracks.js";

const query = new URLSearchParams(location.search);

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
  const state = { on: -1, reached: -1 };
  let map = null;

  // Start times count from the Mixcloud audio. A trimmed YouTube copy can't use them.
  const cutShort = Boolean(playback?.youtube) && !sameLength(mix, playback);
  const offTime = () => cutShort && player.source === "youtube";

  const drift = moveCover();
  const say = (...text) => $("message").replaceChildren(...text);

  const player = new Player($("embed"), {
    mixcloudUrl: mix.mixcloud_url,
    youtube: playback?.youtube,
    title: mix.title,
    onProgress: (position) => {
      drift(position);
      progress(position);
    },
    onError: () =>
      say("YouTube can't play this one here. ", el("a", { href: $("youtube-link").href }, "Open it on YouTube"), "."),
  });

  function choose(source, from = player.position) {
    if (source === player.source) return;
    player.use(source);
    for (const b of $("switch").children) {
      b.setAttribute("aria-pressed", String(b.dataset.source === source));
    }
    $("embed").classList.toggle("show__embed--video", source === "youtube");
    jump(from).then(() => {
      if (offTime() && starts && !$("message").textContent) {
        say("The YouTube copy of this show is shorter, so picking a track switches back to Mixcloud.");
      }
    });
    if (offTime()) progress(null);
  }

  async function jump(seconds) {
    say();
    try {
      if (await player.playFrom(seconds)) return;
      const other = player.source === "mixcloud" && playback?.youtube && !cutShort;
      say(
        "Mixcloud didn't allow that jump. ",
        ...(other
          ? [el("button", { class: "link", type: "button", onclick: () => choose("youtube", seconds) }, "Play it on YouTube"), " instead."]
          : ["Without a paid Mixcloud plan, some listeners can only skip forward."]),
      );
    } catch {
      say(`The player didn't respond. Press play in it, then pick the track again.`);
    }
  }

  const pick = (i) => {
    if (!starts) return;
    if (offTime()) choose("mixcloud", starts[i]);
    else jump(starts[i]);
  };

  function nameCells(track, i) {
    if (!isRevealed(TRACK_NAMES, i, state.reached)) {
      return [el("span", { class: "track__title track__title--hidden" }, starts ? "Shown when it plays" : `Track ${i + 1}`)];
    }
    const { title, credit } = splitName(track.name);
    const artists = artistsOf(credit, known).flatMap((a) => [
      a.before, el("a", { href: `../artists/?a=${encodeURIComponent(a.slug)}` }, a.name),
    ]);
    return [
      el("span", { class: "track__title" }, title ?? "Unnamed track"),
      artists.length ? el("span", { class: "track__artist" }, ...artists) : null,
    ];
  }

  const rows = tracks.map((track, i) => {
    const fits = i ? inKey(tracks[i - 1].key, track.key) : null;
    const name = el("span", { class: "track__name" }, ...nameCells(track, i));
    const row = el(
      "li",
      {
        class: starts ? "track track--clickable" : "track",
        onpointerenter: () => point(i),
        onpointerleave: () => point(null),
        onclick: (e) => !e.target.closest("a, button") && !String(getSelection()) && pick(i),
      },
      starts
        ? el("button", { class: "track__time", type: "button", "aria-label": `Play track ${i + 1} from ${clock(starts[i])}`, onclick: () => pick(i) }, clock(starts[i]))
        : el("span", { class: "track__time" }, String(i + 1)),
      name,
      el("span", { class: "track__bpm" }, tempos[i] ? `${Math.round(tempos[i])}` : ""),
      el("span", { class: fits ? "track__key track__key--in" : "track__key", title: fits ? "In key with the track before" : null }, track.key ?? ""),
    );
    return { row, name };
  });

  function describe(i) {
    const t = tracks[i];
    const { title, credit } = splitName(t.name);
    const shown = isRevealed(TRACK_NAMES, i, state.reached);
    const what = shown && title ? [title, credit].filter(Boolean).join(" by ") : `Track ${i + 1}`;
    const data = [tempos[i] && `${Math.round(tempos[i])} BPM`, t.key, t.energy && `energy ${t.energy}`];
    // Numbers first: if a long name runs out of room, only its end is lost.
    return `${[starts && clock(starts[i]), ...data].filter(Boolean).join(", ")}: ${what}`;
  }

  const changes = tracks.slice(1).map((t, i) => inKey(tracks[i].key, t.key)).filter((v) => v != null);
  const summary = `${changes.filter(Boolean).length} of ${changes.length} changes are in key.`;

  function point(i) {
    map?.point(i);
    rows.forEach(({ row }, n) => row.classList.toggle("is-pointed", n === i));
    $("readout").textContent = i == null ? (state.on >= 0 ? describe(state.on) : summary) : describe(i);
  }

  function progress(position) {
    if (!starts) return;
    const on = position == null || offTime() ? -1 : trackAt(starts, position);
    if (on >= 0 || state.on >= 0) map?.playing(on, on >= 0 ? position : -1);
    if (on === state.on) return;
    state.on = on;
    rows.forEach(({ row }, i) => {
      row.classList.toggle("is-playing", i === on);
      if (i === on) row.setAttribute("aria-current", "true");
      else row.removeAttribute("aria-current");
    });
    if (on > state.reached) {
      const from = state.reached + 1;
      state.reached = on;
      if (TRACK_NAMES !== "full") {
        for (let i = from; i <= on; i++) rows[i].name.replaceChildren(...nameCells(tracks[i], i).filter(Boolean));
      }
    }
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
  $("tracks").replaceChildren(...rows.map((r) => r.row));
  const hidden = TRACK_NAMES !== "full";
  const full = el("a", { href: mix.mixcloud_url, target: "_blank", rel: "noopener noreferrer" }, "Mixcloud");
  $("tracks-note").replaceChildren(...(!tracks.length
    ? ["This show doesn't have a track list yet."]
    : [
      starts
        ? `Pick a track to play the show from there.${hidden ? " Names appear as the show plays." : ""}`
        : "In the order played. This show has no start times, so the list can't follow the player.",
      ...(hidden ? [" ", full, " shows subscribers the full list, where one is added."] : []),
    ]));

  if (playback?.youtube) {
    $("switch").hidden = false;
    $("youtube-link").hidden = false;
    $("youtube-link").href = `https://www.youtube.com/watch?v=${playback.youtube}`;
    for (const b of $("switch").children) b.addEventListener("click", () => choose(b.dataset.source));
  }
  $("links").hidden = false;
  $("show").hidden = false;

  if (tracks.filter((t) => t.key).length >= 3) {
    $("map-section").hidden = false;
    $("map-note").textContent =
      `Each bar is a track. Its row is its key on the Camelot wheel, and orange joins are changes that stay in key. The line on top is tempo, in BPM.`;
    const draw = () => {
      map = drawMap($("map"), {
        show, starts, duration: mix.duration_seconds, onPick: pick, onPoint: point,
        label: `Tempo and key across ${tracks.length} tracks. ${summary} The track list has the same numbers.`,
      });
      if (state.on >= 0) map.playing(state.on, player.position);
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

  const t = Number(query.get("t"));
  if (starts && t > 0) {
    const i = trackAt(starts, t);
    if (i >= 0) {
      rows[i].row.classList.add("is-asked");
      say(el("button", { class: "button button--play", type: "button", onclick: () => jump(starts[i]) }, `Play from ${clock(starts[i])}`));
    }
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
