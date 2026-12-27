/**
 * Track lists: pure functions, no DOM, no network.
 * Reads data/tracklists.json (order, names, key, tempo) next to
 * data/playback.json (start times, YouTube ids).
 * Tested with `node --test tests/`.
 */
import { compatibleKeys } from "./matcher.js";

/** Letters and digits only, no accents: "Tiësto" and "Tiesto" agree. */
export function slugify(text) {
  return String(text)
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/['\u2019`]/g, "")
    .replace(/\$/g, "s")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-+|-+$/g, "");
}

/** "Title (Mix) - Artist" split at the last " - ". A name without one is all title. */
export function splitName(name) {
  if (!name) return { title: null, credit: null };
  const at = name.lastIndexOf(" - ");
  if (at < 1) return { title: name, credit: null };
  let title = name.slice(0, at).trim();
  let credit = name.slice(at + 3).trim();
  // "Song - Artist (Someone Remix)": the version belongs to the title.
  const version = /^(.+?)\s*(\([^()]*\b(?:mix|remix|edit|version|rework|bootleg|take)\))$/i.exec(credit);
  if (version) {
    title += title.includes(version[2]) ? "" : ` ${version[2]}`;
    credit = version[1];
  }
  return { title, credit: credit || null };
}

const FEATURING = /\s+(?:feat\.?|ft\.?|featuring)\s+/i;
// "x" only in lower case or as a lone capital between spaces: "A x B", "A X B".
const JOINED = /\s*,\s+(?:(?:&|and)\s+)?|\s*·\s*|\s+&\s+|\s+(?:and|vs?\.?|x|X|pres\.?)\s+/;

/** "A, B & C ft D" into its smallest pieces, each with the text that came before it. */
function pieces(credit) {
  const out = [];
  let rest = credit.replace(/^[\s&,]+|[\s&,]+$/g, "");
  let before = "";
  while (rest) {
    const hits = [FEATURING.exec(rest), JOINED.exec(rest)].filter(Boolean);
    const hit = hits.sort((a, b) => a.index - b.index || b[0].length - a[0].length)[0];
    if (!hit) {
      out.push({ before, name: rest });
      break;
    }
    if (hit.index > 0) {
      out.push({ before, name: rest.slice(0, hit.index).replace(/\s+&$/, "") });
      before = hit[0];
    } else {
      before += hit[0];
    }
    rest = rest.slice(hit.index + hit[0].length);
  }
  return out;
}

/** "&" and "and" may join two acts, or be part of one act's name. */
const isAmpersand = (text) => /^(&|and)$/.test(text.trim());

/** Pieces grouped where only "&" or "and" stands between them. */
function chains(credit) {
  const out = [];
  for (const piece of pieces(credit)) {
    if (out.length && isAmpersand(piece.before)) out.at(-1).push(piece);
    else out.push([piece]);
  }
  return out;
}

const joined = (parts) => parts.map((p, i) => (i ? p.before : "") + p.name).join("");

/** Every credit that stands by itself somewhere: "Lane 8", and also "Block & Crown". */
export function knownArtists(names) {
  const known = new Set();
  for (const name of names) {
    const { credit } = splitName(name);
    if (credit) for (const chain of chains(credit)) known.add(slugify(joined(chain)));
  }
  return known;
}

/**
 * A credit as a list of { before, name, slug }: joined back, it reads the same.
 * "Lane 8 & Jyll" is two artists, because Lane 8 is credited alone elsewhere.
 * "Above & Beyond" stays one, because neither half ever is.
 */
export function artistsOf(credit, known = new Set()) {
  if (!credit) return [];
  const out = [];
  for (const chain of chains(credit)) {
    const groups = [];
    for (let i = 0; i < chain.length; ) {
      let size = Math.min(chain.length - i, chain.length - 1);
      while (size > 0 && !known.has(slugify(joined(chain.slice(i, i + size))))) size--;
      groups.push({ parts: chain.slice(i, i + (size || 1)), known: size > 0 });
      i += size || 1;
    }
    let last = null;
    for (const group of groups) {
      if (last && !last.known && !group.known) last.parts.push(...group.parts);
      else out.push((last = group));
    }
  }
  return out
    .map(({ parts }) => ({ before: parts[0].before, name: joined(parts), slug: slugify(joined(parts)) }))
    .filter((a) => a.slug);
}

/** Who made the version: "(Solomun Remix)" gives Solomun, if we know the name. */
export function remixersOf(title, known) {
  const found = [];
  for (const [, inside] of String(title || "").matchAll(/[([]([^()[\]]+)[)\]]/g)) {
    const words = inside.split(/\s+/);
    if (!/^((re)?mix|edit|rework|bootleg|version|dub|mashup)$/i.test(words.at(-1))) continue;
    // Longest run of words first: "Hawk. & Inndrive Extended" is no credit, "Hawk. & Inndrive" is.
    for (let n = words.length - 1; n > 0; n--) {
      const credited = artistsOf(words.slice(0, n).join(" "), known).filter((a) => known.has(a.slug));
      if (credited.length) {
        found.push(...credited.map(({ name, slug }) => ({ name, slug })));
        break;
      }
    }
  }
  return found;
}

/**
 * Every artist across the shows, most shows first:
 * { slug, name, shows, appearances: [{ show, index, remix }] }.
 */
export function artistIndex(shows) {
  const names = Object.values(shows).flatMap((s) => s.tracks.map((t) => t.name));
  const known = knownArtists(names);
  const artists = new Map();
  const add = ({ slug, name }, appearance) => {
    if (!artists.has(slug)) artists.set(slug, { slug, spellings: new Map(), appearances: [] });
    const artist = artists.get(slug);
    artist.spellings.set(name, (artist.spellings.get(name) || 0) + 1);
    const seen = artist.appearances.some(
      (a) => a.show === appearance.show && a.index === appearance.index,
    );
    if (!seen) artist.appearances.push(appearance);
  };
  for (const [show, { tracks }] of Object.entries(shows)) {
    tracks.forEach((track, index) => {
      const { title, credit } = splitName(track.name);
      for (const a of artistsOf(credit, known)) add(a, { show, index, remix: false });
      for (const a of remixersOf(title, known)) add(a, { show, index, remix: true });
    });
  }
  const list = [...artists.values()].map(({ slug, spellings, appearances }) => ({
    slug,
    name: [...spellings].sort((a, b) => b[1] - a[1])[0][0],
    shows: new Set(appearances.map((a) => a.show)).size,
    appearances,
  }));
  list.sort((a, b) => b.shows - a.shows || a.name.localeCompare(b.name));
  return { known, list };
}

/** Track lists of the shows in the catalog only, so every link leads somewhere. */
export function listed(mixes, shows) {
  return Object.fromEntries(mixes.filter((m) => shows[m.slug]).map((m) => [m.slug, shows[m.slug]]));
}

/** Start times for a show, or null when they don't line up with its tracks. */
export function startsFor(show, playback) {
  const starts = playback?.starts;
  if (!show || !starts || starts.length !== show.tracks.length) return null;
  return starts.every((s, i) => i === 0 || s > starts[i - 1]) ? starts : null;
}

/**
 * Does the YouTube copy run as long as the show? A shorter one has a piece cut
 * out, so the start times are wrong somewhere in it.
 */
export function sameLength(mix, playback) {
  const [show, video] = [mix.duration_seconds, playback?.youtube_seconds];
  return Boolean(show && video) && Math.abs(show - video) <= 5;
}

/** Which track is on at this second. -1 before the first one. */
export function trackAt(starts, position) {
  let on = -1;
  for (let i = 0; i < starts.length && starts[i] <= position; i++) on = i;
  return on;
}

/** Is this track's name on show yet? */
export function isRevealed(mode, index, reached) {
  return mode === "full" || index <= reached;
}

/** Tempos on one scale: 62 BPM in a 124 BPM set is the same beat counted by halves. */
export function setTempos(tracks) {
  const known = tracks.map((t) => t.bpm).filter(Boolean).sort((a, b) => a - b);
  if (!known.length) return tracks.map(() => null);
  const middle = known[Math.floor(known.length / 2)];
  return tracks.map((t) => {
    if (!t.bpm) return null;
    const near = [0.5, 1, 2].map((f) => t.bpm * f);
    return near.sort((a, b) => Math.abs(a - middle) - Math.abs(b - middle))[0];
  });
}

/** Is the change from one key to the next in key, by the Camelot wheel? null if unknown. */
export function inKey(from, to) {
  return from && to ? compatibleKeys(from).includes(to) : null;
}

/**
 * Which key number sits at the bottom of the map. The Camelot wheel is a
 * circle, so 12 and 1 are neighbours; cut it where the set crosses least.
 */
export function wheelCut(keys) {
  const numbers = keys.filter(Boolean).map((k) => parseInt(k, 10));
  let best = { cut: 1, cost: Infinity };
  for (let cut = 1; cut <= 12; cut++) {
    const rows = numbers.map((n) => (n - cut + 12) % 12);
    const cost = rows.reduce((sum, r, i) => sum + (i ? Math.abs(r - rows[i - 1]) : 0), 0);
    if (cost < best.cost) best = { cut, cost };
  }
  return best.cut;
}

/** "4:07" or "1:04:07", for a start time. */
export function clock(seconds) {
  const s = Math.floor(seconds);
  const pad = (n) => String(n).padStart(2, "0");
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
}
