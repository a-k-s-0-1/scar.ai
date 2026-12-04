"""The development gateway: a checkout that settles without Razorpay.

It exists so a fresh clone can exercise the whole buying flow (order, verify,
credit grant) with no credentials. It is refused unless ``ENVIRONMENT`` is
development, and its signature is a fixed string: it is a simulator, never a
weak production path.
"""

from app.integrations.payments.base import PaymentOrder, PaymentProvider

DEV_SIGNATURE = "dev_signature"
DEV_ORDER_PREFIX = "dev_order_"


class DevPaymentProvider(PaymentProvider):
    """A local stand-in for Razorpay with the same order/verify shape."""

    name = "dev"
    supports_dev_pay = True

    async def create_order(
        self, *, purchase_id: str, amount_paise: int, currency: str
    ) -> PaymentOrder:
        return PaymentOrder(
            provider=self.name,
            order_id=f"{DEV_ORDER_PREFIX}{purchase_id}",
            amount_paise=amount_paise,
            currency=currency,
        )

    def verify_payment(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        return order_id.startswith(DEV_ORDER_PREFIX) and signature == DEV_SIGNATURE
