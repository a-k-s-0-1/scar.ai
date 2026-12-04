"use client";

import React, { Suspense, useEffect } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthForm } from "@/components/auth/AuthForm";
import { AuthShell } from "@/components/auth/AuthShell";
import { readToken } from "@/lib/authToken";
import { safeNextPath } from "@/lib/redirect";

function SignupInner() {
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const router = useRouter();

  useEffect(() => {
    if (readToken()) router.replace(nextPath);
  }, [nextPath, router]);

  return (
    <AuthShell
      title="Start with three research credits, free."
      intro="One quick and one standard run are covered before you pay anything, plus a deep run for the question you want to take further. The starter pack is granted once and never resets."
      footer={
        <>
          Already have an account?{" "}
          <Link
            href={`/login?next=${encodeURIComponent(nextPath)}`}
            style={{ color: "var(--accent-ink)", fontWeight: 600 }}
          >
            Sign in
          </Link>
        </>
      }
    >
      <AuthForm mode="signup" nextPath={nextPath} />
    </AuthShell>
  );
}

export default function SignupPage() {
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
          Loading sign up…
        </div>
      }
    >
      <SignupInner />
    </Suspense>
  );
}
