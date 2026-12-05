import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "SCAR: Self-Correcting Agent for Research",
    short_name: "SCAR",
    description:
      "Autonomous closed-loop research agent that discovers, extracts, cross-examines, and synthesizes verifiable evidence.",
    start_url: "/app",
    scope: "/",
    display: "standalone",
    background_color: "#000000",
    theme_color: "#000000",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
