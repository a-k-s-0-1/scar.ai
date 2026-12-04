"use client";

// The console's account menu: the three balances, where to buy more, and sign
// out. Balances are read from the account the provider just refreshed, so a
// spent or bought credit shows up without a reload.

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronDown, CreditCard, LogOut } from "lucide-react";
import { useAuth } from "@/lib/auth";

const BUCKETS = [
  { key: "basic", label: "Basic", note: "quick runs" },
  { key: "standard", label: "Standard", note: "standard runs" },
  { key: "deep", label: "Deep", note: "deep runs" },
] as const;

export function AccountMenu() {
  const { account, status, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    const onPointerDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, [open]);

  if (status !== "authenticated" || !account) return null;

  async function handleLogout() {
    if (busy) return;
    setBusy(true);
    await logout();
    router.replace("/login");
  }

  const balances = account.balances;

  return (
    <div ref={containerRef} style={{ position: "relative" }}>
      <button
        type="button"
        onClick={() => setOpen((previous) => !previous)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label="Account and credits"
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 8,
          padding: "6px 10px",
          borderRadius: 8,
          border: "1px solid var(--border)",
          background: "var(--bg-subtle)",
          color: "var(--text-secondary)",
          fontFamily: "inherit",
          fontSize: "0.78rem",
          cursor: "pointer",
        }}
      >
        <span className="mono-num" style={{ fontWeight: 600 }}>
          {balances.basic} · {balances.standard} · {balances.deep}
        </span>
        <span>credits</span>
        <ChevronDown size={13} aria-hidden="true" />
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Account"
          className="card"
          style={{
            position: "absolute",
            top: "calc(100% + 8px)",
            right: 0,
            zIndex: 60,
            width: 250,
            padding: "14px 14px 10px",
            boxShadow: "var(--shadow-pop)",
          }}
        >
          <p
            style={{
              fontSize: "0.78rem",
              fontWeight: 600,
              color: "var(--text-primary)",
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              marginBottom: 2,
            }}
            title={account.email}
          >
            {account.display_name || account.email}
          </p>
          {account.display_name && (
            <p
              style={{
                fontSize: "0.72rem",
                color: "var(--text-muted)",
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
                marginBottom: 10,
              }}
              title={account.email}
            >
              {account.email}
            </p>
          )}

          <dl
            style={{
              display: "grid",
              gap: 6,
              margin: "10px 0 12px",
              paddingTop: 10,
              borderTop: "1px solid var(--border)",
            }}
          >
            {BUCKETS.map((bucket) => (
              <div
                key={bucket.key}
                style={{
                  display: "flex",
                  alignItems: "baseline",
                  justifyContent: "space-between",
                  gap: 8,
                }}
              >
                <dt style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                  {bucket.label}
                  <span
                    style={{
                      display: "block",
                      fontSize: "0.68rem",
                      color: "var(--text-muted)",
                    }}
                  >
                    {bucket.note}
                  </span>
                </dt>
                <dd
                  className="mono-num"
                  style={{
                    margin: 0,
                    fontSize: "0.86rem",
                    fontWeight: 700,
                    color: "var(--text-primary)",
                  }}
                >
                  {balances[bucket.key]}
                </dd>
              </div>
            ))}
          </dl>

          <Link
            href="/pricing"
            role="menuitem"
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "8px 10px",
              borderRadius: 8,
              fontSize: "0.82rem",
              fontWeight: 600,
              color: "var(--accent-ink)",
              textDecoration: "none",
            }}
          >
            <CreditCard size={14} aria-hidden="true" />
            Buy credits
          </Link>

          <button
            type="button"
            role="menuitem"
            onClick={() => void handleLogout()}
            disabled={busy}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              width: "100%",
              padding: "8px 10px",
              borderRadius: 8,
              border: "none",
              background: "transparent",
              color: "var(--text-secondary)",
              fontFamily: "inherit",
              fontSize: "0.82rem",
              fontWeight: 600,
              cursor: busy ? "not-allowed" : "pointer",
              textAlign: "left",
            }}
          >
            <LogOut size={14} aria-hidden="true" />
            {busy ? "Signing out…" : "Log out"}
          </button>
        </div>
      )}
    </div>
  );
}
