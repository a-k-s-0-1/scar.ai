import assert from "node:assert/strict";
import test from "node:test";

import { buildRazorpayOptions } from "./razorpay.ts";
import type { CheckoutOrder } from "./types.ts";

const order: CheckoutOrder = {
  provider: "razorpay",
  order_id: "order_123",
  amount_paise: 1100,
  currency: "INR",
  key_id: "rzp_test_key",
};

test("the options carry the order, the public key and the amount", () => {
  const options = buildRazorpayOptions(
    order,
    "Research pack",
    () => {},
    () => {}
  );

  assert.equal(options.key, "rzp_test_key");
  assert.equal(options.order_id, "order_123");
  assert.equal(options.amount, 1100);
  assert.equal(options.currency, "INR");
  assert.equal(options.name, "SCAR");
  assert.equal(options.description, "Research pack");
});

test("neither callback is invented: the caller's are used as given", () => {
  let paid = 0;
  let dismissed = 0;
  const options = buildRazorpayOptions(
    order,
    "Research pack",
    () => {
      paid += 1;
    },
    () => {
      dismissed += 1;
    }
  );

  options.handler({
    razorpay_order_id: "order_123",
    razorpay_payment_id: "pay_1",
    razorpay_signature: "sig",
  });
  options.modal.ondismiss();

  assert.equal(paid, 1);
  assert.equal(dismissed, 1);
});
