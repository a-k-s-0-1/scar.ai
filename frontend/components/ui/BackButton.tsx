"use client";

import React from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";

type BackButtonProps = {
  /** Used when there is no earlier entry in this tab's history (e.g. a fresh tab). */
  fallbackHref?: string;
  label?: string;
  /** Hide the visible label on narrow screens; the aria-label keeps it accessible. */
  compactOnMobile?: boolean;
  className?: string;
  style?: React.CSSProperties;
};

// Returns to whatever the user saw before, not to a fixed page. Falls back to
// `fallbackHref` only when the tab has no earlier entry to go back to.
export function BackButton({
  fallbackHref = "/",
  label = "Back",
  compactOnMobile = false,
  className,
  style,
}: BackButtonProps) {
  const router = useRouter();

  const handleClick = () => {
    if (window.history.length > 1) router.back();
    else router.push(fallbackHref);
  };

  return (
    <button
      type="button"
      onClick={handleClick}
      aria-label={label}
      title={label}
      className={className ?? "btn-secondary back-button"}
      data-compact={compactOnMobile ? "true" : undefined}
      style={style}
    >
      <ArrowLeft size={14} aria-hidden="true" />
      <span className="back-button-label">{label}</span>
    </button>
  );
}
