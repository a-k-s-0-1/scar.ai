"use client";

import React, { Suspense, useEffect } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthForm } from "@/components/auth/AuthForm";
import { AuthShell } from "@/components/auth/AuthShell";
import { readToken } from "@/lib/authToken";
import { safeNextPath } from "@/lib/redirect";

function LoginInner() {
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const router = useRouter();

  // Already signed in: this page has nothing to offer, so go where the
  // user was headed instead of asking them to sign in twice.
  useEffect(() => {
    if (readToken()) router.replace(nextPath);
  }, [nextPath, router]);

  return (
    <AuthShell
      title="Sign in to keep your research."
      intro="Every run, its claims and the credits you have left sit behind one account. Nothing about a finished investigation changes while you are away."
      footer={
        <>
          New to SCAR?{" "}
          <Link
            href={`/signup?next=${encodeURIComponent(nextPath)}`}
            style={{ color: "var(--accent-ink)", fontWeight: 600 }}
          >
            Create an account
          </Link>
        </>
      }
    >
      <AuthForm mode="login" nextPath={nextPath} />
    </AuthShell>
  );
}

export default function LoginPage() {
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
          Loading sign in…
        </div>
      }
    >
      <LoginInner />
    </Suspense>
  );
}
