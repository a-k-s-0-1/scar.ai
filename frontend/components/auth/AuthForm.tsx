"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle } from "lucide-react";
import { login, signup } from "@/lib/api";
import { writeToken } from "@/lib/authToken";

// One form for both pages: they differ in one field, one label and one
// request, and duplicating the form would let the two drift apart.

const MIN_PASSWORD_LENGTH = 8;

export function AuthForm({
  mode,
  nextPath,
}: {
  mode: "login" | "signup";
  nextPath: string;
}) {
  const router = useRouter();
  const isSignup = mode === "signup";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;

    setBusy(true);
    setError(null);
    try {
      const session = isSignup
        ? await signup({
            email: email.trim(),
            password,
            display_name: displayName.trim() || null,
          })
        : await login({ email: email.trim(), password });
      writeToken(session.token);
      // `replace` on purpose: the login page must not stay in history.
      router.replace(nextPath);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : isSignup
            ? "Could not create the account. Try again."
            : "Could not sign in. Try again."
      );
      // Stay on the page so the password can be corrected; the token was
      // never written, so nothing is half-signed-in.
      setBusy(false);
    }
  }

  const labelStyle: React.CSSProperties = {
    display: "block",
    fontSize: "0.74rem",
    fontWeight: 700,
    letterSpacing: "0.04em",
    textTransform: "uppercase",
    color: "var(--text-secondary)",
    marginBottom: 7,
  };

  return (
    <form onSubmit={handleSubmit} noValidate={false}>
      <h2
        style={{
          fontSize: "1.1rem",
          fontWeight: 700,
          letterSpacing: "-0.01em",
          marginBottom: 4,
        }}
      >
        {isSignup ? "Create your account" : "Sign in"}
      </h2>
      <p
        style={{
          fontSize: "0.84rem",
          color: "var(--text-muted)",
          marginBottom: 20,
          lineHeight: 1.5,
        }}
      >
        {isSignup
          ? "The free starter pack is added once, as soon as the account exists."
          : "Your runs and their evidence are waiting behind the same account."}
      </p>

      {error && (
        <div
          role="alert"
          style={{
            display: "flex",
            gap: 8,
            alignItems: "flex-start",
            padding: "10px 12px",
            marginBottom: 14,
            borderRadius: 9,
            background: "var(--danger-soft)",
            border: "1px solid var(--danger-border)",
            color: "var(--danger)",
            fontSize: "0.82rem",
            lineHeight: 1.45,
          }}
        >
          <AlertTriangle
            size={15}
            aria-hidden="true"
            style={{ flexShrink: 0, marginTop: 1 }}
          />
          <span>{error}</span>
        </div>
      )}

      <div style={{ marginBottom: 14 }}>
        <label htmlFor="auth-email" style={labelStyle}>
          Email
        </label>
        <input
          id="auth-email"
          className="input-field"
          type="email"
          name="email"
          autoComplete="email"
          required
          autoFocus
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          disabled={busy}
          placeholder="you@example.com"
        />
      </div>

      {isSignup && (
        <div style={{ marginBottom: 14 }}>
          <label htmlFor="auth-name" style={labelStyle}>
            Display name <span style={{ fontWeight: 500 }}>(optional)</span>
          </label>
          <input
            id="auth-name"
            className="input-field"
            type="text"
            name="nickname"
            autoComplete="nickname"
            maxLength={80}
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
            disabled={busy}
            placeholder="How should the console greet you?"
          />
        </div>
      )}

      <div style={{ marginBottom: 16 }}>
        <label htmlFor="auth-password" style={labelStyle}>
          Password
        </label>
        <input
          id="auth-password"
          className="input-field"
          type="password"
          name={isSignup ? "new-password" : "current-password"}
          autoComplete={isSignup ? "new-password" : "current-password"}
          required
          minLength={isSignup ? MIN_PASSWORD_LENGTH : undefined}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          disabled={busy}
          aria-describedby={isSignup ? "auth-password-hint" : undefined}
        />
        {isSignup && (
          <p
            id="auth-password-hint"
            style={{
              marginTop: 6,
              fontSize: "0.74rem",
              color: "var(--text-muted)",
            }}
          >
            At least {MIN_PASSWORD_LENGTH} characters.
          </p>
        )}
      </div>

      <button
        type="submit"
        className="btn-primary"
        disabled={busy || !email.trim() || !password}
        style={{
          width: "100%",
          padding: "12px",
          fontSize: "0.92rem",
          justifyContent: "center",
        }}
      >
        {busy
          ? isSignup
            ? "Creating the account…"
            : "Signing in…"
          : isSignup
            ? "Create account"
            : "Sign in"}
      </button>
    </form>
  );
}
