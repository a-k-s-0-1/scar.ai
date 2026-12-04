"""Pydantic schemas for the catalogue, checkout and purchase history."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class PackageModel(BaseModel):
    """One catalogue entry, with its derived value and saving."""

    code: str
    name: str
    kind: str
    price_paise: int
    currency: str
    credits: dict[str, int]
    value_paise: int
    saving_paise: int
    saving_percent: float
    purchasable: bool


class PackagesResponse(BaseModel):
    """The public catalogue: the pricing page needs no account to show it."""

    packages: list[PackageModel]
    unit_prices: dict[str, int]
    payments_enabled: bool


class CheckoutRequest(BaseModel):
    """Which pack the browser wants to buy."""

    package_code: str = Field(min_length=1, max_length=40)


class CheckoutResponse(BaseModel):
    """The order the browser opens its checkout with."""

    purchase_id: str
    package: PackageModel
    order: dict[str, Any]
    amount_paise: int
    currency: str
    checkout_ready: bool


class VerifyPaymentRequest(BaseModel):
    """The checkout callback Razorpay hands the browser."""

    purchase_id: str = Field(min_length=1, max_length=64)
    order_id: str = Field(min_length=1, max_length=120)
    payment_id: str = Field(min_length=1, max_length=120)
    signature: str = Field(min_length=1, max_length=256)


class PurchaseModel(BaseModel):
    """One purchase, in the account's history."""

    id: str
    package_code: str
    provider: str
    status: str
    amount_paise: int
    currency: str
    credits: dict[str, int]
    provider_order_id: str
    created_at: datetime
    paid_at: datetime | None = None
    failure_reason: str | None = None


class PurchaseResponse(BaseModel):
    """The result of a verify or a development payment."""

    purchase: PurchaseModel
    balances: dict[str, int]
    #: Credits this call actually added; empty when it was already paid.
    credits_granted: dict[str, int]


class PurchasesResponse(BaseModel):
    """The signed-in account's purchases, newest first."""

    total: int
    purchases: list[PurchaseModel]


class CheckoutStatusResponse(BaseModel):
    """Whether buying is possible here, and which gateway is in use."""

    payments_enabled: bool
    provider: str
    currency: str
    supports_dev_pay: bool


class WebhookResponse(BaseModel):
    """What the webhook answers a gateway that retries on failure."""

    status: str
    purchase_id: str | None = None
