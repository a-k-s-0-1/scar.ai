"""Resolve the configured payment provider once per process."""

from app.api.errors import PaymentConfigurationError
from app.config import Settings, get_settings
from app.integrations.payments.base import PaymentOrder, PaymentProvider
from app.integrations.payments.dev import DevPaymentProvider
from app.integrations.payments.razorpay import RazorpayProvider


class DisabledPaymentProvider(PaymentProvider):
    """Buying is switched off: the catalogue still renders, checkout refuses."""

    name = "disabled"

    @property
    def enabled(self) -> bool:
        return False

    async def create_order(
        self, *, purchase_id: str, amount_paise: int, currency: str
    ) -> PaymentOrder:  # pragma: no cover - guarded by ``enabled``
        raise PaymentConfigurationError("buying credits is disabled here")

    def verify_payment(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        return False


def build_payment_provider(settings: Settings) -> PaymentProvider:
    """Build the provider the settings name, refusing an unserviceable one."""
    provider = settings.PAYMENT_PROVIDER
    if provider == "disabled":
        return DisabledPaymentProvider()
    if provider == "dev":
        return DevPaymentProvider()
    if provider == "razorpay":
        if not (settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET):
            raise PaymentConfigurationError("Razorpay keys are not configured")
        return RazorpayProvider(
            key_id=settings.RAZORPAY_KEY_ID,
            key_secret=settings.RAZORPAY_KEY_SECRET,
            webhook_secret=settings.RAZORPAY_WEBHOOK_SECRET,
            api_url=settings.RAZORPAY_API_URL,
            timeout=settings.PAYMENT_TIMEOUT_SECONDS,
        )
    raise PaymentConfigurationError(f"unknown provider '{provider}'")


_provider: PaymentProvider | None = None


def get_payment_provider() -> PaymentProvider:
    """The process-wide provider, built on first use."""
    global _provider
    if _provider is None:
        _provider = build_payment_provider(get_settings())
    return _provider


def set_payment_provider(provider: PaymentProvider | None) -> None:
    """Replace (or with ``None`` clear) the cached provider, for tests."""
    global _provider
    _provider = provider
