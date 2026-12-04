import type { Metadata } from "next";
import React from "react";
import { AuthGate } from "@/components/auth/AuthGate";

export const metadata: Metadata = {
  title: "Research Console",
  description:
    "Autonomous AI research console featuring iterative knowledge fusion, contradiction detection, and evidence reports.",
};

export default function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // The console needs an account: the gate restores the stored token, then
  // redirects to /login?next=/app when it does not resolve.
  return <AuthGate>{children}</AuthGate>;
}
