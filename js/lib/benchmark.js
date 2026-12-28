/** What the benchmark page says about a run. No DOM here, so it can be tested. */
export const NAMES = { shuffle: "Random order", "key-sort": "Nearest key", curator: "Smoothest path" };

export const nameOf = (c) => c.label ?? NAMES[c.name] ?? c.name;
export const percent = (share) => `${Math.round(share * 100)}%`;
export const ranked = (run) => run.contestants.toSorted((a, b) => b.transitions - a.transitions);

/** Where a model stands against the nearest-key rule, if the gap is clear of luck. */
export function standing(model) {
  const [low, high] = model.against_key_sort.interval_95;
  if (low > 0) return "ahead";
  return high < 0 ? "behind" : "level";
}

/** One sentence on all runs. A model in two runs counts by the one with more sets. */
export function verdict(runs) {
  const models = new Map();
  for (const run of runs.toSorted((a, b) => b.sets - a.sets)) {
    for (const c of run.contestants) if (c.kind === "model" && !models.has(c.name)) models.set(c.name, c);
  }
  const all = [...models.values()];
  const ahead = all.filter((m) => standing(m) === "ahead");
  if (ahead.length) return `So far, ${ahead.map(nameOf).join(" and ")} did better than always playing the nearest key next.`;
  const level = all.filter((m) => standing(m) === "level");
  if (level.length) return `So far, ${level.map(nameOf).join(" and ")} did about as well as always playing the nearest key next. No model has clearly beaten it.`;
  return "So far, no model has done as well as always playing the nearest key next.";
}
