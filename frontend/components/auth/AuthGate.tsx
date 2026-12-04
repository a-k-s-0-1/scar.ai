"use client";

// The console is behind an account: this gate restores the session, sends a
// signed-out visitor to the login page (keeping the page they wanted), and
// only renders the console once an account is loaded.

import React, { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { AuthProvider, useAuth } from "@/lib/auth";
import { loginHrefFor } from "@/lib/redirect";

function Gate({ children }: { children: React.ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (status === "unauthenticated") {
      router.replace(loginHrefFor(pathname || "/app"));
    }
  }, [status, router, pathname]);

  if (status === "authenticated") return <>{children}</>;

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 24,
      }}
    >
      <p
        role="status"
        style={{
          fontSize: "0.88rem",
          color: "var(--text-muted)",
          textAlign: "center",
          maxWidth: "30em",
          lineHeight: 1.6,
        }}
      >
        {status === "loading"
          ? "Restoring your account…"
          : "Taking you to the sign-in page…"}
      </p>
    </div>
  );
}

export function AuthGate({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <Gate>{children}</Gate>
    </AuthProvider>
  );
}
