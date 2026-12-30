/**
 * The set map: every track as a bar on the Camelot wheel, laid flat, with the
 * tempo above it. Bars that follow each other in key are joined in orange.
 */
import { svg } from "./lib/dom.js";
import { clock, inKey, setTempos, wheelCut } from "./lib/tracks.js";

const LEFT = 34;
const TEMPO = { top: 8, height: 46 };
const ROW = 15;
const KEYS_TOP = 78;
const BAR = 13;

export function spans(show, starts, duration) {
  const n = show.tracks.length;
  if (!starts) return show.tracks.map((_, i) => [i / n, (i + 1) / n]);
  const end = Math.max(duration || 0, starts[n - 1] + 60);
  return starts.map((s, i) => [s / end, (starts[i + 1] ?? end) / end]);
}

export function drawMap(node, { show, starts, duration, label, onPick, onPoint }) {
  const width = Math.max(node.clientWidth, 280);
  const { tracks } = show;
  const x = (f) => LEFT + f * (width - LEFT - 2);
  const at = spans(show, starts, duration).map(([a, b]) => [x(a), x(b)]);
  const cut = wheelCut(tracks.map((t) => t.key));
  const row = (key) => 11 - ((parseInt(key, 10) - cut + 12) % 12);
  const y = (key) => KEYS_TOP + row(key) * ROW + ROW / 2;
  const bottom = KEYS_TOP + 12 * ROW;
  const height = bottom + 22;

  const tempos = setTempos(tracks);
  const known = tempos.filter(Boolean);
  const low = Math.min(...known);
  const high = Math.max(...known);
  const ty = (bpm) =>
    TEMPO.top + TEMPO.height - (high === low ? 0.5 : (bpm - low) / (high - low)) * (TEMPO.height - 8);

  const chart = svg("svg", { width, height, viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });

  // Rows of the wheel, numbered.
  for (let r = 0; r < 12; r++) {
    const number = ((cut + (11 - r) - 1) % 12) + 1;
    const mid = KEYS_TOP + r * ROW + ROW / 2;
    chart.append(
      svg("line", { class: "map__grid", x1: LEFT, x2: width, y1: mid, y2: mid }),
      svg("text", { class: "map__axis", x: LEFT - 8, y: mid + 3.5, "text-anchor": "end" }, String(number)),
    );
  }

  // Tempo, as a stepped line.
  if (known.length) {
    let path = "";
    tempos.forEach((bpm, i) => {
      // A track without a tempo leaves a gap rather than a guess.
      if (!bpm) return;
      path += `${i && tempos[i - 1] ? "L" : "M"}${at[i][0]},${ty(bpm)}H${at[i][1]}`;
    });
    chart.append(svg("path", { class: "map__tempo", d: path }));
    for (const bpm of new Set([high, low])) {
      chart.append(
        svg("text", { class: "map__axis", x: LEFT - 8, y: ty(bpm) + 3.5, "text-anchor": "end" }, String(Math.round(bpm))),
      );
    }
  }

  // Joins between neighbours, then the bars on top.
  tracks.forEach((t, i) => {
    const next = tracks[i + 1];
    const fits = next && inKey(t.key, next.key);
    if (fits == null || !next) return;
    const edge = at[i][1];
    // An in-key join runs the full height of both bars, so it shows on one row too.
    const reach = fits ? BAR / 2 + 1 : 0;
    const ends = [y(t.key), y(next.key)];
    chart.append(
      svg("line", {
        class: fits ? "map__join map__join--in" : "map__join",
        x1: edge, x2: edge, y1: Math.min(...ends) - reach, y2: Math.max(...ends) + reach,
      }),
    );
  });

  const bars = tracks.map((t, i) => {
    const [a, b] = at[i];
    const group = svg("g", { class: "map__track" });
    if (t.key) {
      group.append(
        svg("rect", { class: "map__bar", x: a + 1, y: y(t.key) - BAR / 2, width: Math.max(b - a - 2, 2), height: BAR, rx: 3 }),
      );
      if (b - a > 24) {
        group.append(
          svg("text", { class: "map__key", x: (a + b) / 2, y: y(t.key) + 3.5, "text-anchor": "middle" }, t.key),
        );
      }
    }
    // The whole column answers, not just the bar.
    group.append(
      svg("rect", {
        class: "map__hit", x: a, y: 0, width: b - a, height: bottom,
        onpointerenter: () => onPoint(i),
        onpointerleave: () => onPoint(null),
        onclick: () => onPick?.(i),
      }),
    );
    chart.append(group);
    return group;
  });

  const edges = starts
    ? [[LEFT, "start", clock(0)], [width - 2, "end", clock(duration || starts.at(-1))]]
    : [[LEFT, "start", "First track"], [width - 2, "end", "Last track"]];
  for (const [ex, anchor, text] of edges) {
    chart.append(svg("text", { class: "map__axis", x: ex, y: height - 5, "text-anchor": anchor }, text));
  }
  const head = svg("line", { class: "map__head", y1: 0, y2: bottom, x1: -10, x2: -10 });
  chart.append(head);

  node.classList.toggle("map--clickable", Boolean(onPick));
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", label);
  node.replaceChildren(chart);

  const end = starts ? Math.max(duration || 0, starts.at(-1) + 60) : null;
  return {
    playing(index, position) {
      bars.forEach((b, i) => b.classList.toggle("is-playing", i === index));
      if (end) {
        const px = position < 0 ? -10 : x(Math.min(position / end, 1));
        head.setAttribute("x1", px);
        head.setAttribute("x2", px);
      }
    },
    point(index) {
      bars.forEach((b, i) => b.classList.toggle("is-pointed", i === index));
    },
  };
}
