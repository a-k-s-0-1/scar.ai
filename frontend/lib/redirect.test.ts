import assert from "node:assert/strict";
import test from "node:test";

import { DEFAULT_AFTER_AUTH, loginHrefFor, safeNextPath } from "./redirect.ts";

test("a site-relative path is followed", () => {
  assert.equal(safeNextPath("/pricing"), "/pricing");
  assert.equal(safeNextPath("/app?q=storage"), "/app?q=storage");
});

test("an absolute or protocol-relative URL is refused", () => {
  assert.equal(safeNextPath("https://evil.example/steal"), DEFAULT_AFTER_AUTH);
  assert.equal(safeNextPath("//evil.example/steal"), DEFAULT_AFTER_AUTH);
  assert.equal(safeNextPath("/\\evil.example"), DEFAULT_AFTER_AUTH);
  assert.equal(safeNextPath("pricing"), DEFAULT_AFTER_AUTH);
  assert.equal(safeNextPath(null), DEFAULT_AFTER_AUTH);
  assert.equal(safeNextPath(""), DEFAULT_AFTER_AUTH);
});

test("the login link keeps the page the user wanted", () => {
  assert.equal(loginHrefFor("/pricing"), "/login?next=%2Fpricing");
  assert.equal(loginHrefFor("https://evil.example"), "/login?next=%2Fapp");
});
