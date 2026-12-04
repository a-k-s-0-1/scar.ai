import assert from "node:assert/strict";
import test from "node:test";

import {
  creditBucket,
  creditsLabel,
  formatPaise,
  hasCreditFor,
  totalCredits,
} from "./pricing.ts";

test("a shallow research spends a basic credit", () => {
  assert.equal(creditBucket("shallow"), "basic");
  assert.equal(creditBucket("standard"), "standard");
  assert.equal(creditBucket("deep"), "deep");
});

test("only a positive balance counts as a credit", () => {
  const balances = { basic: 0, standard: 1, deep: 0 };
  assert.equal(hasCreditFor(balances, "shallow"), false);
  assert.equal(hasCreditFor(balances, "standard"), true);
  assert.equal(hasCreditFor(balances, "deep"), false);
});

test("paise are formatted as rupees without losing the paise", () => {
  assert.equal(formatPaise(1100), "₹11");
  assert.equal(formatPaise(8000), "₹80");
  assert.equal(formatPaise(840), "₹8.40");
  assert.equal(formatPaise(0), "Free");
  assert.equal(formatPaise(-100), "Free");
});

test("a pack's credits read as one line", () => {
  assert.equal(
    creditsLabel({ basic: 3, standard: 1, deep: 1 }),
    "3 basic · 1 standard · 1 deep"
  );
  assert.equal(totalCredits({ basic: 3, standard: 1, deep: 1 }), 5);
});
