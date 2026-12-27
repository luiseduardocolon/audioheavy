/** The benchmark page: one chart and one table per run in data/benchmark.json. */
import { $, el, load } from "./lib/dom.js";
import { nameOf, percent, ranked, verdict } from "./lib/benchmark.js";

const day = (iso) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" });

function chart(run) {
  const top = Math.max(...run.contestants.map((c) => c.transitions));
  return el(
    "ul",
    { class: "bars" },
    ...ranked(run).map((c) =>
      el(
        "li",
        { class: c.kind === "model" ? "bars__row bars__row--model" : "bars__row" },
        el("span", { class: "bars__name" }, nameOf(c), el("small", {}, c.kind === "model" ? "AI model" : "No AI")),
        el("span", { class: "bars__track" },
          el("span", { class: "bars__bar", style: `width:${(c.transitions / top) * 100}%` }),
          el("span", { class: "bars__value" }, percent(c.transitions))),
      ),
    ),
  );
}

function table(run) {
  const share = (key) => (c) => (c[key] == null ? "" : percent(c[key]));
  const columns = [
    ["Transitions", share("transitions")],
    ["Order", share("order")],
    ["Surprises", share("surprises")],
    ["No order", (c) => c.invalid ?? ""],
    ["Seconds a set", (c) => c.seconds_per_set ?? ""],
  ].filter(([, value]) => run.contestants.some((c) => value(c) !== ""));
  return el("div", { class: "scores" },
    el("table", {},
      el("thead", {}, el("tr", {}, ...["Contestant", ...columns.map(([h]) => h)].map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, ...ranked(run).map((c) =>
        el("tr", {}, el("th", { scope: "row" }, nameOf(c)), ...columns.map(([, value]) => el("td", {}, String(value(c))))))),
    ),
  );
}

function section(run) {
  const id = `run-${run.sets}`;
  return el("section", { class: "bench__run", "aria-labelledby": id },
    el("h2", { id }, run.latest ? `My ${run.sets} newest recorded sets` : `All ${run.sets} recorded sets`),
    el("p", { class: "note" }, `Share of my transitions found. Measured ${day(run.date)}${run.hardware ? ` on ${run.hardware}` : ""}.`),
    chart(run),
    el("details", {}, el("summary", {}, "All the numbers"), table(run)));
}

async function init() {
  try {
    const { runs } = await load("benchmark.json");
    $("verdict").textContent = verdict(runs);
    $("runs").replaceChildren(...runs.map(section));
  } catch (err) {
    $("verdict").textContent = "The scores didn't load. Reload the page to try again.";
    console.error(err);
  }
}

init();
