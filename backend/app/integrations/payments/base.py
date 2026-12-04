"""The payment provider interface, so no route imports a gateway directly."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class PaymentOrder:
    """A provider order the browser opens its checkout with."""

    provider: str
    order_id: str
    amount_paise: int
    currency: str
    #: The public key the browser needs (Razorpay ``key_id``); never a secret.
    key_id: str | None = None

    def to_payload(self) -> dict[str, str | int | None]:
        return {
            "provider": self.provider,
            "order_id": self.order_id,
            "amount_paise": self.amount_paise,
            "currency": self.currency,
            "key_id": self.key_id,
        }


class PaymentProvider(ABC):
    """What the checkout, verify and webhook routes need from a gateway."""

    name: str = "base"
    #: Whether this gateway can settle a purchase without a real payment.
    supports_dev_pay: bool = False

    @property
    def enabled(self) -> bool:
        """Whether buying is possible at all on this deployment."""
        return True

    @abstractmethod
    async def create_order(
        self, *, purchase_id: str, amount_paise: int, currency: str
    ) -> PaymentOrder:
        """Create an order at the gateway for one purchase."""

    @abstractmethod
    def verify_payment(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        """Check a checkout callback came from the gateway and was not altered."""

    def verify_webhook(self, *, body: bytes, signature: str) -> dict | None:
        """Return the parsed event when the signature verifies, else ``None``."""
        return None
