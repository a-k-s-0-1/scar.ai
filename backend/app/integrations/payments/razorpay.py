"""Razorpay orders, checkout signatures and webhook verification.

The checkout callback is verified locally with HMAC-SHA256 over
``order_id|payment_id`` using the key secret, so a forged callback cannot
grant credits. The webhook is verified over the *raw* request body with the
webhook secret, so a re-serialised payload cannot pass.
"""

import hashlib
import hmac
import json

import httpx

from app.api.errors import ExternalAPIError
from app.integrations.payments.base import PaymentOrder, PaymentProvider


class RazorpayProvider(PaymentProvider):
    """The live gateway."""

    name = "razorpay"

    def __init__(
        self,
        *,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
        api_url: str,
        timeout: float,
    ) -> None:
        self.key_id = key_id
        self.key_secret = key_secret
        self.webhook_secret = webhook_secret
        self.api_url = api_url.rstrip("/")
        self.timeout = timeout

    async def create_order(
        self, *, purchase_id: str, amount_paise: int, currency: str
    ) -> PaymentOrder:
        payload = {
            "amount": amount_paise,
            "currency": currency,
            # Razorpay caps a receipt at 40 characters; the purchase id is 36.
            "receipt": purchase_id,
            "payment_capture": 1,
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.api_url}/v1/orders",
                    auth=(self.key_id, self.key_secret),
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise ExternalAPIError(
                "razorpay", f"order request failed: {exc}"
            ) from exc

        if response.status_code >= 400:
            raise ExternalAPIError(
                "razorpay",
                f"order rejected ({response.status_code}): {response.text[:200]}",
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise ExternalAPIError("razorpay", "order response was not JSON") from exc

        order_id = body.get("id")
        if not order_id:
            raise ExternalAPIError("razorpay", "order response had no id")
        return PaymentOrder(
            provider=self.name,
            order_id=str(order_id),
            amount_paise=int(body.get("amount") or amount_paise),
            currency=str(body.get("currency") or currency),
            key_id=self.key_id,
        )

    def verify_payment(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        if not (order_id and payment_id and signature):
            return False
        expected = hmac.new(
            self.key_secret.encode("utf-8"),
            f"{order_id}|{payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def verify_webhook(self, *, body: bytes, signature: str) -> dict | None:
        if not self.webhook_secret or not signature:
            return None
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"), body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return None
        try:
            parsed = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return parsed if isinstance(parsed, dict) else None
