/**
 * Vibe / BPM Matcher: pure functions, no DOM, no network.
 * Filters and ranks mixes from data/mixes.json entirely in the browser.
 * Tested with `node --test tests/`.
 */

/** Vibe presets map a mood to genre tags used in data/mixes.json. */
export const VIBES = {
  "sunset-tropical": { label: "Sunset tropical", genres: ["tropical house"] },
  "afro-latin": { label: "Afro & Latin", genres: ["afro house", "latin house"] },
  "deep-melodic": { label: "Deep & melodic", genres: ["deep house", "melodic house", "deep tech house"] },
  "hip-disco": { label: "Hip & disco", genres: ["hip house", "nu-disco", "disco house"] },
  "tech": { label: "Tech", genres: ["tech house", "trap house"] },
};

const CAMELOT = /^(1[0-2]|[1-9])([AB])$/;

/**
 * Harmonically compatible Camelot keys: the key itself, its relative
 * major/minor (same number, other letter) and one step either way on the wheel.
 */
export function compatibleKeys(key) {
  const m = CAMELOT.exec(String(key || "").trim().toUpperCase());
  if (!m) return [];
  const n = Number(m[1]);
  const letter = m[2];
  const other = letter === "A" ? "B" : "A";
  const up = (n % 12) + 1;
  const down = ((n + 10) % 12) + 1;
  return [`${n}${letter}`, `${n}${other}`, `${up}${letter}`, `${down}${letter}`];
}

/** Sorted, de-duplicated genre tags across all mixes. */
export function allGenres(mixes) {
  return [...new Set(mixes.flatMap((m) => m.genres || []))].sort();
}

/** "1:02:46" or "32:56" from seconds. */
export function formatDuration(seconds) {
  if (seconds == null || Number.isNaN(seconds)) return "";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = String(seconds % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

/**
 * Does a mix pass the hard filters? Unknown BPM or key never matches an
 * active BPM or key filter, so the matcher never pretends to know.
 * criteria: { genres: string[], bpmMin?: number, bpmMax?: number, key?: string, harmonic?: boolean }
 */
export function matches(mix, criteria = {}) {
  const { bpmMin, bpmMax, key, harmonic } = criteria;
  if (bpmMin != null && (mix.bpm_max == null || mix.bpm_max < bpmMin)) return false;
  if (bpmMax != null && (mix.bpm_min == null || mix.bpm_min > bpmMax)) return false;
  if (key) {
    const wanted = harmonic ? compatibleKeys(key) : [String(key).toUpperCase()];
    const keys = (mix.camelot_keys || []).map((k) => k.toUpperCase());
    if (!keys.some((k) => wanted.includes(k))) return false;
  }
  const genres = criteria.genres || [];
  if (genres.length && !genres.some((g) => (mix.genres || []).includes(g))) return false;
  return true;
}

/** How many of the wanted genres a mix carries. */
export function genreScore(mix, genres = []) {
  return genres.filter((g) => (mix.genres || []).includes(g)).length;
}

/**
 * Filter, then rank: more matching genres first, then newest episode,
 * then original order. Returns a new array.
 */
export function rank(mixes, criteria = {}) {
  const genres = criteria.genres || [];
  return mixes
    .map((mix, i) => ({ mix, i }))
    .filter(({ mix }) => matches(mix, criteria))
    .sort(
      (a, b) =>
        genreScore(b.mix, genres) - genreScore(a.mix, genres) ||
        (b.mix.episode ?? -1) - (a.mix.episode ?? -1) ||
        a.i - b.i,
    )
    .map(({ mix }) => mix);
}

/** Mixcloud widget URL for a show page URL. */
export function widgetUrl(mixcloudUrl) {
  const path = new URL(mixcloudUrl).pathname;
  return `https://player-widget.mixcloud.com/widget/iframe/?hide_cover=1&autoplay=0&feed=${encodeURIComponent(path)}`;
}
