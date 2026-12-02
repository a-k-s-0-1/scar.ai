import assert from "node:assert/strict";
import test from "node:test";

import {
  clearActiveSession,
  loadActiveSession,
  saveActiveSession,
} from "./sessionStore.ts";
import type { ResearchSession } from "./types.ts";

// Node has no window/localStorage, so the store is exercised against a stub. The
// helpers must also survive a blocked or corrupt store: that is the difference
// between "cannot resume" and "the console crashes on load".
function installStorage(): Map<string, string> {
  const data = new Map<string, string>();
  (globalThis as unknown as { window: unknown }).window = {
    localStorage: {
      getItem: (key: string) => (data.has(key) ? data.get(key) : null),
      setItem: (key: string, value: string) => {
        data.set(key, value);
      },
      removeItem: (key: string) => {
        data.delete(key);
      },
    },
  };
  return data;
}

const session: ResearchSession = {
  id: "s-1",
  question: "Is the storage market ready?",
  depth: "shallow",
  status: "running",
  created_at: "2026-12-02T00:00:00Z",
  updated_at: "2026-12-02T00:00:00Z",
};

test("a saved session round-trips unchanged", () => {
  installStorage();
  saveActiveSession(session);
  assert.deepEqual(loadActiveSession(), session);
});

test("a cleared session loads as nothing to resume", () => {
  installStorage();
  saveActiveSession(session);
  clearActiveSession();
  assert.equal(loadActiveSession(), null);
});

test("a corrupt entry is ignored instead of throwing", () => {
  const data = installStorage();
  data.set("scar.activeSession", "{not json");
  assert.equal(loadActiveSession(), null);
});

test("an entry without an id is not treated as a session", () => {
  const data = installStorage();
  data.set("scar.activeSession", JSON.stringify({ question: "Only a question" }));
  assert.equal(loadActiveSession(), null);
});
