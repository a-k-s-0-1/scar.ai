"use client";

import React, { useEffect, useRef } from "react";
import { FlaskConical } from "lucide-react";
import { creditsLabel, formatPaise } from "@/lib/pricing";
import type { PackageModel } from "@/lib/types";

/**
 * The development checkout window. It stands in for Razorpay Checkout when the
 * backend runs the dev provider, so buying always shows a payment step and
 * nothing is granted until the user confirms it.
 */
export default function DevCheckoutDialog({
  pack,
  busy,
  onConfirm,
  onCancel,
}: {
  pack: PackageModel;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    dialogRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onCancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, onCancel]);

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 80,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 20,
        background: "var(--overlay)",
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="dev-checkout-title"
        tabIndex={-1}
        className="card"
        style={{
          width: "min(420px, 100%)",
          padding: "20px 20px 18px",
          boxShadow: "var(--shadow-pop)",
          outline: "none",
        }}
      >
        <p
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            fontSize: "0.72rem",
            fontWeight: 700,
            color: "var(--accent-ink)",
            marginBottom: 10,
          }}
        >
          <FlaskConical size={13} aria-hidden="true" />
          Test checkout · no money is charged
        </p>
        <h2
          id="dev-checkout-title"
          style={{ fontSize: "1rem", fontWeight: 700, marginBottom: 4 }}
        >
          {pack.name}
        </h2>
        <p style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginBottom: 16 }}>
          {creditsLabel(pack.credits)}
        </p>

        <dl
          style={{
            display: "flex",
            justifyContent: "space-between",
            padding: "12px 0",
            borderTop: "1px solid var(--border)",
            borderBottom: "1px solid var(--border)",
            marginBottom: 16,
          }}
        >
          <dt style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>Total</dt>
          <dd className="mono-num" style={{ margin: 0, fontWeight: 800 }}>
            {formatPaise(pack.price_paise)}
          </dd>
        </dl>

        <div style={{ display: "flex", gap: 10, justifyContent: "flex-end" }}>
          <button
            type="button"
            className="btn-secondary"
            onClick={onCancel}
            disabled={busy}
            style={{ padding: "9px 14px", fontSize: "0.84rem" }}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={onConfirm}
            disabled={busy}
            style={{ padding: "9px 14px", fontSize: "0.84rem" }}
          >
            {busy ? "Adding credits…" : `Pay ${formatPaise(pack.price_paise)} (test)`}
          </button>
        </div>
      </div>
    </div>
  );
}
