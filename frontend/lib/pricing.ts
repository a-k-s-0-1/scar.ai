// Money and credit helpers for the pricing page and the account menu.
//
// Every price arrives in paise, so it is formatted here and never divided in a
// component: a display that computes its own rounding shows ₹8.4 one place and
// ₹8.40 another.

import type { CreditBalances, CreditBucket, DepthLevel } from "./types";

/**
 * The credit bucket a research depth spends from.
 *
 * `shallow` is the cheap tier and spends a basic credit; the two deeper
 * depths spend at their own name. This mirrors the backend exactly, so the
 * console never asks for the wrong depth's remaining balance.
 */
export function creditBucket(depth: DepthLevel): CreditBucket {
  return depth === "shallow" ? "basic" : depth;
}

export function hasCreditFor(
  balances: CreditBalances,
  depth: DepthLevel
): boolean {
  return (balances[creditBucket(depth)] ?? 0) > 0;
}

export function totalCredits(balances: {
  basic: number;
  standard: number;
  deep: number;
}): number {
  return (
    (balances.basic ?? 0) + (balances.standard ?? 0) + (balances.deep ?? 0)
  );
}

/** Format paise as rupees: 1100 -> "₹11", 840 -> "₹8.40", 0 -> "Free". */
export function formatPaise(paise: number): string {
  if (!Number.isFinite(paise) || paise <= 0) return "Free";
  const rupees = paise / 100;
  return `₹${Number.isInteger(rupees) ? String(rupees) : rupees.toFixed(2)}`;
}

/** "3 basic · 1 standard · 1 deep" — the credits a pack contains. */
export function creditsLabel(credits: {
  basic: number;
  standard: number;
  deep: number;
}): string {
  return `${credits.basic} basic · ${credits.standard} standard · ${credits.deep} deep`;
}
