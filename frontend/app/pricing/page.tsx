"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertTriangle, ArrowLeft, Check } from "lucide-react";
import {
  devPay,
  getCheckoutStatus,
  listPackages,
  startCheckout,
  verifyPayment,
} from "@/lib/api";
import { readToken } from "@/lib/authToken";
import { creditsLabel, formatPaise } from "@/lib/pricing";
import { openRazorpayCheckout } from "@/lib/razorpay";
import DevCheckoutDialog from "@/components/billing/DevCheckoutDialog";
import type {
  CheckoutStatus,
  PackageModel,
  PackagesResponse,
  PurchaseResult,
} from "@/lib/types";

function PackCard({
  pack,
  busy,
  canBuy,
  onBuy,
}: {
  pack: PackageModel;
  busy: boolean;
  canBuy: boolean;
  onBuy: (pack: PackageModel) => void;
}) {
  const isStarter = pack.kind === "starter";
  return (
    <article
      className="card"
      style={{
        padding: "20px 18px",
        display: "flex",
        flexDirection: "column",
        gap: 10,
        border: isStarter
          ? "1px solid var(--accent-border)"
          : "1px solid var(--border)",
      }}
    >
      <header>
        <h2
          style={{
            fontSize: "0.82rem",
            fontWeight: 700,
            color: "var(--text-secondary)",
            marginBottom: 6,
          }}
        >
          {pack.name}
        </h2>
        <p
          className="mono-num"
          style={{
            fontSize: "1.55rem",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            color: "var(--text-primary)",
          }}
        >
          {isStarter ? "Free" : formatPaise(pack.price_paise)}
        </p>
      </header>

      <p
        style={{
          fontSize: "0.78rem",
          lineHeight: 1.5,
          color: "var(--text-secondary)",
        }}
      >
        {creditsLabel(pack.credits)}
      </p>

      {isStarter ? (
        <p
          style={{
            fontSize: "0.74rem",
            color: "var(--text-muted)",
            lineHeight: 1.5,
            marginTop: "auto",
          }}
        >
          Granted once when you sign up. Never sold, never reset.
        </p>
      ) : (
        <dl
          style={{
            display: "flex",
            gap: 14,
            margin: "0 0 4px",
            fontSize: "0.74rem",
            color: "var(--text-muted)",
          }}
        >
          <div>
            <dt style={{ display: "inline" }}>Worth </dt>
            <dd style={{ display: "inline", margin: 0 }}>
              {formatPaise(pack.value_paise)}
            </dd>
          </div>
          <div>
            <dt style={{ display: "inline" }}>Save </dt>
            <dd
              style={{ display: "inline", margin: 0, fontWeight: 700 }}
            >
              {formatPaise(pack.saving_paise)} ({pack.saving_percent}%)
            </dd>
          </div>
        </dl>
      )}

      {isStarter ? (
        <Link
          href="/signup?next=%2Fpricing"
          className="btn-secondary"
          style={{
            marginTop: "auto",
            padding: "10px",
            fontSize: "0.82rem",
            textAlign: "center",
            textDecoration: "none",
            justifyContent: "center",
          }}
        >
          Create an account
        </Link>
      ) : (
        <button
          type="button"
          className="btn-primary"
          onClick={() => onBuy(pack)}
          disabled={busy || !canBuy}
          style={{
            marginTop: "auto",
            padding: "10px",
            fontSize: "0.84rem",
            justifyContent: "center",
          }}
        >
          {busy ? "Opening checkout…" : `Buy for ${formatPaise(pack.price_paise)}`}
        </button>
      )}
    </article>
  );
}

export default function PricingPage() {
  const router = useRouter();
  const [catalogue, setCatalogue] = useState<PackagesResponse | null>(null);
  const [status, setStatus] = useState<CheckoutStatus | null>(null);
  const [buying, setBuying] = useState<string | null>(null);
  const [result, setResult] = useState<PurchaseResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [devCheckout, setDevCheckout] = useState<{
    pack: PackageModel;
    purchaseId: string;
  } | null>(null);
  const [paying, setPaying] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const [packs, checkout] = await Promise.all([
          listPackages(),
          getCheckoutStatus(),
        ]);
        if (cancelled) return;
        setCatalogue(packs);
        setStatus(checkout);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof Error
            ? err.message
            : "Could not load the packs. Is the backend running?"
        );
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const buy = useCallback(
    async (pack: PackageModel) => {
      setError(null);
      setResult(null);

      if (!readToken()) {
        router.push("/login?next=%2Fpricing");
        return;
      }

      setBuying(pack.code);
      try {
        const checkout = await startCheckout(pack.code);

        if (checkout.order.provider === "dev") {
          // The development gateway has no real window, so show a test one.
          // Credits are granted only when the user confirms it.
          setDevCheckout({ pack, purchaseId: checkout.purchase_id });
          return;
        }

        const opened = await openRazorpayCheckout(
          checkout.order,
          pack.name,
          (response) => {
            void (async () => {
              try {
                setResult(
                  await verifyPayment({
                    purchase_id: checkout.purchase_id,
                    order_id: response.razorpay_order_id,
                    payment_id: response.razorpay_payment_id,
                    signature: response.razorpay_signature,
                  })
                );
              } catch (err) {
                setError(
                  err instanceof Error
                    ? err.message
                    : "The payment could not be verified. Try again before paying again."
                );
              }
            })();
          },
          () => setError("Checkout was closed before paying. No credits were added.")
        );

        if (!opened) {
          setError(
            "Razorpay Checkout could not load. Check your connection and try again."
          );
        }
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Could not start the purchase."
        );
      } finally {
        setBuying(null);
      }
    },
    [router]
  );

  const confirmDevCheckout = useCallback(async () => {
    if (!devCheckout) return;
    setPaying(true);
    setError(null);
    try {
      setResult(await devPay(devCheckout.purchaseId));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "The test payment could not be completed."
      );
    } finally {
      setPaying(false);
      setDevCheckout(null);
    }
  }, [devCheckout]);

  const cancelDevCheckout = useCallback(() => {
    setDevCheckout(null);
    setError("Checkout was cancelled. No credits were added.");
  }, []);

  const packs = catalogue?.packages ?? [];
  const canBuy = Boolean(catalogue?.payments_enabled);

  return (
    <main className="landing-container" style={{ padding: "40px 0 64px" }}>
      <Link
        href="/"
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 6,
          fontSize: "0.82rem",
          color: "var(--text-muted)",
          textDecoration: "none",
          marginBottom: 28,
        }}
      >
        <ArrowLeft size={14} aria-hidden="true" />
        Back to SCAR
      </Link>

      <header style={{ maxWidth: "42em", marginBottom: 28 }}>
        <h1
          style={{
            fontSize: "clamp(1.8rem, 4vw, 2.5rem)",
            fontWeight: 800,
            letterSpacing: "-0.025em",
            lineHeight: 1.1,
            marginBottom: 12,
          }}
        >
          Pay for depth, not for a subscription.
        </h1>
        <p
          style={{
            fontSize: "0.98rem",
            lineHeight: 1.65,
            color: "var(--text-secondary)",
          }}
        >
          A credit is one research at one depth. Packs never expire, and any
          credit you hold lets you start that run straight away.
        </p>
      </header>

      {error && (
        <div
          role="alert"
          style={{
            display: "flex",
            gap: 8,
            alignItems: "flex-start",
            padding: "12px 14px",
            marginBottom: 18,
            maxWidth: "44em",
            borderRadius: 10,
            background: "var(--danger-soft)",
            border: "1px solid var(--danger-border)",
            color: "var(--danger)",
            fontSize: "0.84rem",
            lineHeight: 1.5,
          }}
        >
          <AlertTriangle
            size={15}
            aria-hidden="true"
            style={{ flexShrink: 0, marginTop: 2 }}
          />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div
          role="status"
          style={{
            padding: "12px 14px",
            marginBottom: 18,
            maxWidth: "44em",
            borderRadius: 10,
            background: "var(--accent-soft)",
            border: "1px solid var(--accent-border)",
            color: "var(--text-secondary)",
            fontSize: "0.84rem",
            lineHeight: 1.5,
          }}
        >
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
              fontWeight: 700,
              color: "var(--accent-ink)",
              marginRight: 6,
            }}
          >
            <Check size={15} aria-hidden="true" />
            Credits added.
          </span>
          <span className="mono-num">
            {result.balances.basic} basic · {result.balances.standard} standard ·{" "}
            {result.balances.deep} deep
          </span>
        </div>
      )}

      {catalogue === null && !error && (
        <p
          role="status"
          style={{ fontSize: "0.88rem", color: "var(--text-muted)" }}
        >
          Loading the packs…
        </p>
      )}

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(186px, 1fr))",
          gap: 14,
        }}
      >
        {packs.map((pack) => (
          <PackCard
            key={pack.code}
            pack={pack}
            busy={buying === pack.code}
            canBuy={canBuy}
            onBuy={(chosen) => void buy(chosen)}
          />
        ))}
      </div>

      {catalogue && (
        <div
          style={{
            marginTop: 24,
            maxWidth: "44em",
            display: "grid",
            gap: 10,
            fontSize: "0.82rem",
            color: "var(--text-muted)",
            lineHeight: 1.6,
          }}
        >
          <p className="mono-num">
            Unit price: basic ₹0.80 · standard ₹2 · deep ₹4
          </p>
          <p>
            Each run spends one credit for the depth you picked. When a depth runs
            out, buy a pack to keep going.
          </p>
          {!catalogue.payments_enabled && (
            <p style={{ color: "var(--text-secondary)" }}>
              Buying is switched off on this deployment. Existing credits still
              work.
            </p>
          )}
          {status?.supports_dev_pay && (
            <p style={{ color: "var(--text-secondary)" }}>
              Development checkout: buying opens a test payment window that
              charges nothing. Credits are added only when you confirm it.
            </p>
          )}
        </div>
      )}
      {devCheckout && (
        <DevCheckoutDialog
          pack={devCheckout.pack}
          busy={paying}
          onConfirm={() => void confirmDevCheckout()}
          onCancel={cancelDevCheckout}
        />
      )}
    </main>
  );
}
