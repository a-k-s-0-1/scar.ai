"use client";

import React, {
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Menu, Sparkles } from "lucide-react";
import { ResearchForm } from "@/components/research/ResearchForm";
import { BackButton } from "@/components/ui/BackButton";
import { AccountMenu } from "@/components/billing/AccountMenu";
import { ResearchDashboard } from "@/components/research/ResearchDashboard";
import { EvaluationDashboard } from "@/components/research/EvaluationDashboard";
import { MemoryPanel } from "@/components/research/MemoryPanel";
import { Sidebar, type AppView } from "@/components/layout/Sidebar";
import { SettingsPanel } from "@/components/panels/SettingsPanel";
import { AboutPanel } from "@/components/panels/AboutPanel";
import { getSession } from "@/lib/api";
import { useResearchSocket } from "@/lib/useResearchSocket";
import {
  clearActiveSession,
  loadActiveSession,
  saveActiveSession,
} from "@/lib/sessionStore";
import { sanitizeSearchQuery } from "@/lib/sanitize";
import type { ResearchSession } from "@/lib/types";

const VIEW_TITLES: Record<AppView, string> = {
  home: "New research",
  research: "Investigation",
  evaluation: "RL evaluation",
  memory: "Long-term memory",
  settings: "Settings",
  about: "About",
};

const APP_VIEWS: readonly AppView[] = [
  "home",
  "research",
  "evaluation",
  "memory",
  "settings",
  "about",
];

// The view and open investigation live in the URL so browser Back, Forward and
// reload all land on the same screen.
function appHref(view: AppView, sessionId?: string | null): string {
  const params = new URLSearchParams();
  if (view !== "home") params.set("view", view);
  if (view === "research" && sessionId) params.set("session", sessionId);
  const query = params.toString();
  return query ? `/app?${query}` : "/app";
}

function readAppRoute(): { view: AppView; sessionId: string | null } {
  const params = new URLSearchParams(window.location.search);
  const sessionId = params.get("session");
  const requested = params.get("view") as AppView | null;
  const view = APP_VIEWS.includes(requested as AppView)
    ? (requested as AppView)
    : sessionId
      ? "research"
      : "home";
  return { view, sessionId };
}

// Passing null data lets Next.js's patched history methods copy its internal
// router state onto the entry. Writing custom state would otherwise make Back
// trigger a full page reload.
function pushAppHref(href: string) {
  const current = `${window.location.pathname}${window.location.search}`;
  if (current !== href) window.history.pushState(null, "", href);
}

function replaceAppHref(href: string) {
  window.history.replaceState(null, "", href);
}

function ResearchConsoleInner() {
  const searchParams = useSearchParams();
  const initialQuery = useMemo(() => {
    const raw = searchParams.get("q");
    return sanitizeSearchQuery(raw);
  }, [searchParams]);

  const [view, setView] = useState<AppView>(() => {
    const requested = searchParams.get("view") as AppView | null;
    if (APP_VIEWS.includes(requested as AppView)) return requested as AppView;
    return searchParams.get("session") ? "research" : "home";
  });
  const [session, setSession] = useState<ResearchSession | null>(null);
  const sessionIdRef = useRef<string | null>(null);
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [navOpen, setNavOpen] = useState(false);
  const [navCollapsed, setNavCollapsed] = useState(false);

  const { messages, activity, isConnected, connect, disconnect } =
    useResearchSocket();

  const restoredRef = useRef(false);

  // The pointer is only worth keeping while the run can still be resumed.
  useEffect(() => {
    const last = messages[messages.length - 1];
    if (!last) return;
    if (
      last.type === "completed" ||
      last.type === "stopped" ||
      last.type === "error"
    ) {
      clearActiveSession();
    }
  }, [messages]);

  const isDrawerViewport = () =>
    typeof window !== "undefined" &&
    window.matchMedia("(max-width: 1024px)").matches;

  const showMenu = useCallback(() => {
    if (isDrawerViewport()) setNavOpen(true);
    else setNavCollapsed(false);
  }, []);

  const hideMenu = useCallback(() => {
    if (isDrawerViewport()) setNavOpen(false);
    else setNavCollapsed(true);
  }, []);

  const handleResearchStart = useCallback(
    (newSession: ResearchSession) => {
      pushAppHref(appHref("research", newSession.id));
      saveActiveSession(newSession);
      setSession(newSession);
      setView("research");
      setRefreshTrigger((prev) => prev + 1);
      connect(newSession.id);
    },
    [connect]
  );

  const handleSelectSession = useCallback(
    (selected: ResearchSession) => {
      setSession(selected);
      setView("research");
      setNavOpen(false);
      if (
        selected.status === "running" ||
        selected.status === "initializing"
      ) {
        saveActiveSession(selected);
        connect(selected.id);
      } else {
        clearActiveSession();
        disconnect();
      }
    },
    [connect, disconnect]
  );

  useEffect(() => {
    sessionIdRef.current = session?.id ?? null;
  }, [session]);

  // Shows a session by id, typically after Back/Forward or a reload. Results
  // for an id the user has already navigated away from are discarded.
  const openSessionById = useCallback(
    (sessionId: string) => {
      getSession(sessionId)
        .then((fetched) => {
          if (readAppRoute().sessionId !== sessionId) return;
          handleSelectSession(fetched);
        })
        .catch(() => {
          if (readAppRoute().sessionId !== sessionId) return;
          replaceAppHref(appHref("research"));
          setSession(null);
        });
    },
    [handleSelectSession]
  );

  // Applies a view/session pair without touching history. Used by in-app
  // navigation (after pushing), popstate, and the initial restore.
  const applyRoute = useCallback(
    (nextView: AppView, sessionId: string | null) => {
      setNavOpen(false);
      if (nextView === "home") {
        disconnect();
        clearActiveSession();
        setSession(null);
        setRefreshTrigger((prev) => prev + 1);
        setView("home");
        return;
      }
      setView(nextView);
      if (
        nextView === "research" &&
        sessionId &&
        sessionId !== sessionIdRef.current
      ) {
        openSessionById(sessionId);
      }
    },
    [disconnect, openSessionById]
  );

  const navigate = useCallback(
    (next: AppView) => {
      pushAppHref(appHref(next, sessionIdRef.current));
      applyRoute(next, next === "research" ? sessionIdRef.current : null);
    },
    [applyRoute]
  );

  const selectSession = useCallback(
    (selected: ResearchSession) => {
      pushAppHref(appHref("research", selected.id));
      handleSelectSession(selected);
    },
    [handleSelectSession]
  );

  // A reload mid-run lands back on the investigation instead of the home form.
  // The restore runs once, on mount, and is deferred a tick so hydration has
  // finished and the effect does not trigger a second synchronous render.
  useEffect(() => {
    const handle = window.setTimeout(() => {
      // The guard is set inside the callback, not before it: React runs effects
      // twice in development, and the first run's cleanup cancels its timer, so
      // a guard set on mount would swallow the restore entirely.
      if (restoredRef.current) return;
      restoredRef.current = true;
      const stored = loadActiveSession();
      let target = readAppRoute();
      // A bare /app after a reload resumes the stored run, as before.
      if (stored && target.view === "home" && !target.sessionId) {
        target = { view: "research", sessionId: stored.id };
        replaceAppHref(appHref("research", stored.id));
      }
      if (stored && target.sessionId === stored.id) {
        setSession(stored);
        setView(target.view);
        if (
          stored.status === "running" ||
          stored.status === "initializing"
        ) {
          connect(stored.id);
        }
        return;
      }
      if (target.view !== "home" || target.sessionId) {
        applyRoute(target.view, target.sessionId);
      }
    }, 0);
    return () => window.clearTimeout(handle);
  }, [applyRoute, connect]);

  // Browser Back/Forward between in-app views.
  useEffect(() => {
    const onPopState = () => {
      const route = readAppRoute();
      applyRoute(route.view, route.sessionId);
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [applyRoute]);

  return (
    <div
      className={`app-shell${navCollapsed ? " nav-collapsed" : ""}${
        navOpen ? " nav-drawer-open" : ""
      }`}
    >
      <Sidebar
        active={view}
        hasSession={session !== null}
        onNavigate={navigate}
        currentSessionId={session?.id}
        onSelectSession={selectSession}
        refreshTrigger={refreshTrigger}
        open={navOpen}
        onClose={hideMenu}
      />

      <div className="app-col">
        <header className="app-header">
          <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0, flex: 1 }}>
            <button
              type="button"
              className="icon-button menu-button"
              onClick={showMenu}
              aria-label="Show menu"
              aria-controls="app-sidebar"
              aria-expanded={navOpen}
              title="Show menu"
            >
              <Menu size={18} aria-hidden="true" />
            </button>

            {view !== "home" && (
              <BackButton fallbackHref="/app" label="Back" compactOnMobile />
            )}

            <div className="app-header-title">
              <span
                className="app-header-eyebrow"
                style={{
                  display: "block",
                  fontSize: "0.66rem",
                  fontWeight: 700,
                  letterSpacing: "0.09em",
                  textTransform: "uppercase",
                  color: "var(--text-muted)",
                }}
              >
                Self-Correcting Agent for Research - SCAR
              </span>
              <h1
                style={{
                  fontSize: "1rem",
                  fontWeight: 700,
                  color: "var(--text-primary)",
                  letterSpacing: "-0.01em",
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {VIEW_TITLES[view]}
              </h1>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <AccountMenu />
            <Link
              href="/"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                fontSize: "0.78rem",
                color: "var(--text-muted)",
                textDecoration: "none",
                padding: "6px 12px",
                borderRadius: 8,
                border: "1px solid var(--border)",
                background: "var(--bg-subtle)",
                transition: "all 0.15s ease",
              }}
              title="Return to SCAR Overview & Documentation"
              aria-label="Overview"
            >
              <ArrowLeft size={13} aria-hidden="true" />
              <span className="app-header-overview-label">Overview</span>
            </Link>
          </div>
        </header>

        <main className="app-main">
          {view === "home" && (
            <div className="main-narrow">
              <ResearchForm
                key={initialQuery}
                onStart={handleResearchStart}
                initialQuestion={initialQuery}
              />
            </div>
          )}

          {view === "research" &&
            (session ? (
              <ResearchDashboard
                session={session}
                messages={messages}
                activity={activity}
                isConnected={isConnected}
                onReset={() => navigate("home")}
                onStartSession={handleResearchStart}
              />
            ) : (
              <div
                className="card main-narrow"
                style={{
                  padding: "32px 28px",
                  textAlign: "center",
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  gap: 12,
                }}
              >
                <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem" }}>
                  No investigation is open. Start a new question or pick one from
                  the past investigations list.
                </p>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => navigate("home")}
                  style={{ padding: "10px 18px", fontSize: "0.85rem" }}
                >
                  <Sparkles size={15} aria-hidden="true" />
                  Start a new research
                </button>
              </div>
            ))}

          {view === "evaluation" && (
            <div className="main-narrow">
              <EvaluationDashboard />
            </div>
          )}

          {view === "memory" && (
            <div className="main-narrow">
              <MemoryPanel sessionId={session?.id} />
            </div>
          )}

          {view === "settings" && (
            <div className="main-narrow">
              <SettingsPanel />
            </div>
          )}

          {view === "about" && (
            <div className="main-narrow">
              <AboutPanel />
            </div>
          )}
        </main>

        <footer className="app-footer">
          <p style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
            Self-Correcting Agent for Research - SCAR · IKF Knowledge Fusion × JEV Decision
            Engine
          </p>
          <button
            type="button"
            onClick={() => navigate("about")}
            style={{
              background: "none",
              border: "none",
              color: "var(--accent-ink)",
              fontSize: "0.75rem",
              fontWeight: 600,
              cursor: "pointer",
              padding: 0,
            }}
          >
            Technology stack
          </button>
        </footer>
      </div>
    </div>
  );
}

export default function AppConsolePage() {
  return (
    <Suspense
      fallback={
        <div
          style={{
            minHeight: "100vh",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            color: "var(--text-muted)",
            fontSize: "0.88rem",
          }}
        >
          Initializing SCAR Research Console...
        </div>
      }
    >
      <ResearchConsoleInner />
    </Suspense>
  );
}
