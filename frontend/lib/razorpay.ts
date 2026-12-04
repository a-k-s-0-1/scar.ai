// Razorpay Checkout: the public options builder and the script loader.
//
// The key id here is the gateway's *public* key, returned by the backend with
// the order. No secret ever reaches the browser: the signature is verified by
// the backend, and this file only opens the checkout window.

import type { CheckoutOrder } from "./types";

export const CHECKOUT_SCRIPT_URL =
  "https://checkout.razorpay.com/v1/checkout.js";

export interface RazorpayHandlerResponse {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

export interface RazorpayOptions {
  key: string;
  amount: number;
  currency: string;
  name: string;
  description: string;
  order_id: string;
  handler: (response: RazorpayHandlerResponse) => void;
  modal: { ondismiss: () => void };
  theme: { color: string };
}

/** The options `new Razorpay(options).open()` expects, from one order. */
export function buildRazorpayOptions(
  order: CheckoutOrder,
  description: string,
  onSuccess: (response: RazorpayHandlerResponse) => void,
  onDismiss: () => void
): RazorpayOptions {
  return {
    key: order.key_id || "",
    amount: order.amount_paise,
    currency: order.currency,
    name: "SCAR",
    description,
    order_id: order.order_id,
    handler: onSuccess,
    modal: { ondismiss: onDismiss },
    // The accent the page already uses, so the window is not a stranger.
    theme: { color: "#fca311" },
  };
}

interface RazorpayWindow extends Window {
  Razorpay?: new (options: RazorpayOptions) => { open: () => void };
}

/** Load Checkout once; resolves false when the script cannot be loaded. */
export function loadRazorpayCheckout(): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(false);
  const scope = window as RazorpayWindow;
  if (scope.Razorpay) return Promise.resolve(true);

  return new Promise((resolve) => {
    const existing = document.querySelector<HTMLScriptElement>(
      `script[src="${CHECKOUT_SCRIPT_URL}"]`
    );
    if (existing) {
      existing.addEventListener("load", () => resolve(Boolean(scope.Razorpay)));
      existing.addEventListener("error", () => resolve(false));
      return;
    }
    const script = document.createElement("script");
    script.src = CHECKOUT_SCRIPT_URL;
    script.async = true;
    script.onload = () => resolve(Boolean(scope.Razorpay));
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

/** Open the checkout for one order; resolves false if it cannot open. */
export async function openRazorpayCheckout(
  order: CheckoutOrder,
  description: string,
  onSuccess: (response: RazorpayHandlerResponse) => void,
  onDismiss: () => void
): Promise<boolean> {
  const loaded = await loadRazorpayCheckout();
  const scope = window as RazorpayWindow;
  if (!loaded || !scope.Razorpay) return false;
  new scope.Razorpay(
    buildRazorpayOptions(order, description, onSuccess, onDismiss)
  ).open();
  return true;
}
