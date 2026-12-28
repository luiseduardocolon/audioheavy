import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { nameOf, ranked, standing, verdict } from "../js/lib/benchmark.js";

const { runs } = JSON.parse(readFileSync(new URL("../data/benchmark.json", import.meta.url), "utf8"));
const model = (name, low, high) => ({ name, kind: "model", against_key_sort: { interval_95: [low, high] } });
const run = (sets, ...contestants) => ({ sets, contestants });

test("a gap counts only when its whole interval is on one side of zero", () => {
  assert.equal(standing(model("a", 0.01, 0.1)), "ahead");
  assert.equal(standing(model("a", -0.1, 0.1)), "level");
  assert.equal(standing(model("a", -0.1, -0.01)), "behind");
});

test("the verdict goes by the run with more sets", () => {
  const small = run(20, model("a", 0.01, 0.2));
  assert.match(verdict([small]), /a \(20 sets\) did better/);
  assert.match(verdict([small, run(88, model("a", -0.2, -0.1))]), /no model has done as well/);
  assert.match(verdict([small, run(88, model("a", -0.1, 0.1))]), /a \(88 sets\) did about as well/);
});

test("every published run has the rules to compare with, and complete scores", () => {
  for (const { contestants, sets } of runs) {
    for (const rule of ["shuffle", "key-sort", "curator"]) assert.ok(contestants.some((c) => c.name === rule));
    for (const c of contestants) {
      assert.ok(nameOf(c));
      for (const score of ["order", "transitions", "surprises"]) assert.ok(c[score] >= 0 && c[score] <= 1);
      if (c.kind === "model") assert.ok(c.invalid <= sets && standing(c));
    }
    assert.equal(ranked({ contestants }).length, contestants.length);
  }
});
