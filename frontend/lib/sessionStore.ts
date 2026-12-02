"use client";

// The active investigation survives a reload. Before this, closing the tab (or
// refreshing) mid-run dropped the user back to the home form even though the run
// and its stored event log were both still there; the only way back was the history
// list. The entry is a pointer, not a cache: it is cleared as soon as the run ends.

import type { ResearchSession } from "./types";

const STORAGE_KEY = "scar.activeSession";

export function loadActiveSession(): ResearchSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<ResearchSession> | null;
    if (!parsed || typeof parsed.id !== "string") return null;
    // Only the fields the console needs to reopen the investigation; the server
    // remains the source of truth for everything else.
    return {
      id: parsed.id,
      question: typeof parsed.question === "string" ? parsed.question : "",
      depth: parsed.depth ?? "standard",
      status: parsed.status ?? "running",
      created_at: parsed.created_at ?? "",
      updated_at: parsed.updated_at ?? "",
    };
  } catch {
    // Corrupt entry or blocked storage: behave as if nothing was saved.
    return null;
  }
}

export function saveActiveSession(session: ResearchSession): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } catch {
    // Blocked or full storage: the run still works, it just cannot be resumed.
  }
}

export function clearActiveSession(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nothing to do: a failed clear must not break leaving the session.
  }
}
