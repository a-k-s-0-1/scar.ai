import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import { THEME_BOOTSTRAP_SCRIPT } from "@/lib/theme-script";
import "./globals.css";

const plexSans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
  variable: "--font-plex-sans",
});

// Monospaced companion for metrics, iteration counters, and log timestamps;
// tabular figures keep live-updating numbers from shifting width.
const plexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  display: "swap",
  variable: "--font-plex-mono",
});

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#000000" },
  ],
};

export const metadata: Metadata = {
  title: {
    default: "SCAR: Self-Correcting Agent for Research",
    template: "%s | SCAR",
  },
  description:
    "Autonomous AI research agent with iterative knowledge fusion, empirical contradiction detection, dynamic multi-tier model routing, and evidence-grounded reports.",
  keywords: [
    "SCAR",
    "AI research agent",
    "knowledge graph",
    "autonomous agent",
    "Iterative Knowledge Fusion",
    "IKF",
    "Judgment Evaluation Vector",
    "JEV",
    "deep research",
    "contradiction detection",
  ],
  authors: [{ name: "SCAR AI Team" }],
  icons: {
    icon: "/icon.svg",
    shortcut: "/icon.svg",
    apple: "/icon.svg",
  },
  openGraph: {
    title: "SCAR: Self-Correcting Agent for Research",
    description:
      "Autonomous closed-loop research agent that discovers, extracts, cross-examines, and synthesizes verifiable evidence without hallucinations.",
    type: "website",
    siteName: "SCAR Research",
  },
  twitter: {
    card: "summary_large_image",
    title: "SCAR: Self-Correcting Agent for Research",
    description:
      "Autonomous closed-loop research agent powered by Iterative Knowledge Fusion and multi-LLM reasoning.",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={`h-full ${plexSans.variable} ${plexMono.variable}`}
      suppressHydrationWarning
    >
      <head>
        {/* Inline and synchronous on purpose: the stored choice must land on
            <html> before the first paint, otherwise the page flashes the wrong
            theme. Kept as a plain script so it runs at parse time. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOTSTRAP_SCRIPT }} />
      </head>
      <body className="min-h-full" suppressHydrationWarning>
        {children}
      </body>
    </html>
  );
}
