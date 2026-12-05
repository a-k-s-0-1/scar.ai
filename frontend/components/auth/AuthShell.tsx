"use client";

import React from "react";
import Link from "next/link";
import { ArrowLeft, Sparkles } from "lucide-react";
import { BackButton } from "@/components/ui/BackButton";

// The sign-in and sign-up pages share one layout: what an account is for on
// the left, the form on the right. Small facts, not a sales page.

const FACTS = [
  { label: "Starter", value: "3 · 1 · 1", note: "free, once" },
  { label: "Packs", value: "₹11–₹80", note: "15 to 72 credits" },
  { label: "Without credit", value: "One card", note: "15–30s" },
];

export function AuthShell({
  title,
  intro,
  children,
  footer,
}: {
  title: string;
  intro: string;
  children: React.ReactNode;
  footer: React.ReactNode;
}) {
  return (
    <main
      className="landing-container"
      style={{
        minHeight: "100vh",
        display: "grid",
        gridTemplateColumns: "minmax(0, 1fr)",
        alignItems: "center",
      }}
    >
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0, 1.15fr) minmax(0, 1fr)",
          gap: 48,
          alignItems: "center",
          padding: "48px 0",
        }}
        className="auth-split"
      >
        <section style={{ maxWidth: 460 }}>
          <div style={{ marginBottom: 20 }}>
            <BackButton fallbackHref="/" label="Back" />
          </div>
          <Link
            href="/"
            aria-label="SCAR: Self-Correcting Agent for Research Home"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 10,
              textDecoration: "none",
              marginBottom: 28,
            }}
          >
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                width: 32,
                height: 32,
                borderRadius: 10,
                background: "var(--accent)",
                color: "var(--on-accent)",
              }}
            >
              <Sparkles size={17} aria-hidden="true" />
            </span>
            <span
              style={{
                fontSize: "1.05rem",
                fontWeight: 800,
                letterSpacing: "-0.02em",
                color: "var(--text-primary)",
              }}
            >
              SCAR
            </span>
          </Link>

          <h1
            style={{
              fontSize: "clamp(1.7rem, 3.4vw, 2.35rem)",
              fontWeight: 800,
              lineHeight: 1.12,
              letterSpacing: "-0.02em",
              marginBottom: 14,
              textWrap: "balance",
            }}
          >
            {title}
          </h1>
          <p
            style={{
              fontSize: "0.98rem",
              lineHeight: 1.65,
              color: "var(--text-secondary)",
              maxWidth: "34em",
              marginBottom: 26,
            }}
          >
            {intro}
          </p>

          <dl
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))",
              gap: "14px 18px",
              borderTop: "1px solid var(--border)",
              paddingTop: 18,
              margin: 0,
            }}
          >
            {FACTS.map((fact) => (
              <div key={fact.label}>
                <dt
                  style={{
                    fontSize: "0.7rem",
                    fontWeight: 600,
                    color: "var(--text-muted)",
                    marginBottom: 4,
                  }}
                >
                  {fact.label}
                </dt>
                <dd
                  className="mono-num"
                  style={{
                    margin: 0,
                    fontSize: "0.95rem",
                    fontWeight: 700,
                    color: "var(--text-primary)",
                  }}
                >
                  {fact.value}
                </dd>
                <dd
                  style={{
                    margin: 0,
                    fontSize: "0.72rem",
                    color: "var(--text-muted)",
                  }}
                >
                  {fact.note}
                </dd>
              </div>
            ))}
          </dl>

          <Link
            href="/pricing"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
              marginTop: 24,
              fontSize: "0.82rem",
              fontWeight: 600,
              color: "var(--accent-ink)",
              textDecoration: "none",
            }}
          >
            <ArrowLeft size={14} aria-hidden="true" />
            See the packs and unit prices
          </Link>
        </section>

        <section>
          <div className="card" style={{ padding: "26px 24px" }}>
            {children}
          </div>
          <div
            style={{
              marginTop: 14,
              fontSize: "0.8rem",
              color: "var(--text-muted)",
              textAlign: "center",
            }}
          >
            {footer}
          </div>
        </section>
      </div>
    </main>
  );
}
