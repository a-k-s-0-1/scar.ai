"""Catalogue, Razorpay checkout and webhook, and development pay.

The gateway is never called for real: a fake ``httpx.AsyncClient`` stands in
for Razorpay's orders endpoint, and signatures are computed from the same
secrets the provider was built with, so verification is the real code.
"""

import hashlib
import hmac
import json

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database.models import CreditTransaction, Purchase
from app.integrations.payments import razorpay as razorpay_module
from app.integrations.payments.base import PaymentOrder
from app.integrations.payments.dev import DevPaymentProvider
from app.integrations.payments.factory import (
    build_payment_provider,
    set_payment_provider,
)
from app.integrations.payments.razorpay import RazorpayProvider
from app.services.billing.credits import get_balances
from app.services.billing.packages import ensure_package_catalog


pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def catalogue(db_session: AsyncSession) -> None:
    await ensure_package_catalog(db_session)


@pytest.fixture(autouse=True)
def no_background_research(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.api.routes.research.launch_research_task", lambda session_id: None
    )


@pytest.fixture
def razorpay() -> RazorpayProvider:
    """Install a Razorpay provider with known test secrets."""
    provider = RazorpayProvider(
        key_id="rzp_test_key",
        key_secret="rzp_test_secret",
        webhook_secret="rzp_test_webhook",
        api_url="https://api.razorpay.test",
        timeout=5.0,
    )
    set_payment_provider(provider)
    yield provider
    set_payment_provider(None)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def signup(client: AsyncClient, email: str = "buyer@example.com") -> dict:
    res = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "correct horse battery"},
    )
    assert res.status_code == 201, res.text
    return res.json()


class _FakeResponse:
    status_code = 200
    text = ""

    def json(self) -> dict:
        return {"id": "order_test_1", "amount": 1100, "currency": "INR"}


class _FakeClient:
    """Stands in for ``httpx.AsyncClient`` around the orders endpoint."""

    calls: list[dict] = []

    def __init__(self, *args: object, **kwargs: object) -> None:
        pass

    async def __aenter__(self) -> "_FakeClient":
        return self

    async def __aexit__(self, *args: object) -> bool:
        return False

    async def post(self, url: str, **kwargs: object) -> _FakeResponse:
        _FakeClient.calls.append({"url": url, **kwargs})
        return _FakeResponse()


async def test_the_catalogue_shows_exact_prices_values_and_savings(
    client: AsyncClient, catalogue: None
) -> None:
    """The public catalogue needs no account and prices every pack exactly."""
    res = await client.get("/api/billing/packages")
    assert res.status_code == 200
    body = res.json()

    assert body["unit_prices"] == {"basic": 80, "standard": 200, "deep": 400}
    assert body["payments_enabled"] is True

    packs = {pack["code"]: pack for pack in body["packages"]}
    assert packs["pack_11"]["credits"] == {"basic": 5, "standard": 3, "deep": 2}
    assert packs["pack_11"]["value_paise"] == 1800
    assert packs["pack_11"]["saving_paise"] == 700
    assert packs["pack_25"]["saving_paise"] == 500
    assert packs["pack_45"]["saving_paise"] == 1500
    assert packs["pack_80"]["saving_paise"] == 4000

    # The starter pack is granted at signup and never sold.
    assert packs["starter"]["purchasable"] is False
    assert packs["starter"]["price_paise"] == 0
    assert packs["pack_11"]["purchasable"] is True


async def test_the_dev_gateway_buys_a_pack_exactly_once(
    client: AsyncClient, db_session: AsyncSession, catalogue: None
) -> None:
    """A development purchase grants 5/3/2 once, and a repeat grants nothing."""
    body = await signup(client)
    headers = bearer(body["token"])

    checkout = await client.post(
        "/api/billing/checkout",
        json={"package_code": "pack_11"},
        headers=headers,
    )
    assert checkout.status_code == 201, checkout.text
    order = checkout.json()
    assert order["order"]["provider"] == "dev"
    assert order["amount_paise"] == 1100
    purchase_id = order["purchase_id"]

    paid = await client.post(
        f"/api/billing/purchases/{purchase_id}/dev-pay", headers=headers
    )
    assert paid.status_code == 201, paid.text
    assert paid.json()["credits_granted"] == {"basic": 5, "standard": 3, "deep": 2}
    assert paid.json()["balances"] == {"basic": 8, "standard": 4, "deep": 3}
    assert paid.json()["purchase"]["status"] == "paid"

    again = await client.post(
        f"/api/billing/purchases/{purchase_id}/dev-pay", headers=headers
    )
    assert again.status_code == 201
    assert again.json()["credits_granted"] == {}
    assert again.json()["balances"] == {"basic": 8, "standard": 4, "deep": 3}

    grants = (
        await db_session.execute(
            select(CreditTransaction).where(CreditTransaction.kind == "purchase")
        )
    ).scalars().all()
    assert len(grants) == 3  # one ledger row per depth, never two grants

    history = await client.get("/api/billing/purchases", headers=headers)
    assert history.json()["total"] == 1


async def test_the_starter_pack_is_not_purchasable(
    client: AsyncClient, catalogue: None
) -> None:
    """Buying the free starter pack answers 404 instead of selling it."""
    body = await signup(client)
    res = await client.post(
        "/api/billing/checkout",
        json={"package_code": "starter"},
        headers=bearer(body["token"]),
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "PurchaseUnavailableError"


async def test_dev_pay_does_not_exist_on_the_live_gateway(
    client: AsyncClient, db_session: AsyncSession, catalogue: None,
    razorpay: RazorpayProvider,
) -> None:
    """With Razorpay configured the development endpoint answers 404."""
    body = await signup(client)
    headers = bearer(body["token"])
    purchase = Purchase(
        account_id=body["account"]["id"],
        package_code="pack_11",
        provider="razorpay",
        provider_order_id="order_live_1",
        status="created",
        amount_paise=1100,
        currency="INR",
        credits={"basic": 5, "standard": 3, "deep": 2},
    )
    db_session.add(purchase)
    await db_session.commit()

    res = await client.post(
        f"/api/billing/purchases/{purchase.id}/dev-pay", headers=headers
    )
    assert res.status_code == 404


async def test_razorpay_checkout_opens_the_order_at_the_gateway(
    client: AsyncClient, catalogue: None, monkeypatch: pytest.MonkeyPatch,
    razorpay: RazorpayProvider,
) -> None:
    """Checkout posts the amount and receipt, and returns the public key only."""
    _FakeClient.calls = []
    monkeypatch.setattr(razorpay_module.httpx, "AsyncClient", _FakeClient)

    body = await signup(client)
    res = await client.post(
        "/api/billing/checkout",
        json={"package_code": "pack_11"},
        headers=bearer(body["token"]),
    )
    assert res.status_code == 201, res.text
    order = res.json()["order"]
    assert order["order_id"] == "order_test_1"
    assert order["key_id"] == "rzp_test_key"
    assert _FakeClient.calls[0]["url"] == "https://api.razorpay.test/v1/orders"
    assert _FakeClient.calls[0]["json"]["amount"] == 1100


async def test_razorpay_verify_and_replayed_webhook_grant_once(
    client: AsyncClient, db_session: AsyncSession, catalogue: None,
    monkeypatch: pytest.MonkeyPatch, razorpay: RazorpayProvider,
) -> None:
    """A verified callback and a replayed webhook together grant exactly once."""
    monkeypatch.setattr(razorpay_module.httpx, "AsyncClient", _FakeClient)

    body = await signup(client)
    headers = bearer(body["token"])
    account_id = body["account"]["id"]
    checkout = await client.post(
        "/api/billing/checkout",
        json={"package_code": "pack_11"},
        headers=headers,
    )
    purchase_id = checkout.json()["purchase_id"]

    signature = hmac.new(
        b"rzp_test_secret", b"order_test_1|pay_test_1", hashlib.sha256
    ).hexdigest()
    verified = await client.post(
        "/api/billing/verify",
        json={
            "purchase_id": purchase_id,
            "order_id": "order_test_1",
            "payment_id": "pay_test_1",
            "signature": signature,
        },
        headers=headers,
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["credits_granted"] == {"basic": 5, "standard": 3, "deep": 2}

    event = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test_1",
                        "order_id": "order_test_1",
                        "amount": 1100,
                        "currency": "INR",
                    }
                }
            },
        }
    ).encode()
    webhook_signature = hmac.new(
        b"rzp_test_webhook", event, hashlib.sha256
    ).hexdigest()

    webhook = await client.post(
        "/api/billing/webhook",
        content=event,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": webhook_signature,
        },
    )
    assert webhook.status_code == 200, webhook.text
    assert webhook.json()["status"] == "already_paid"

    assert await get_balances(db_session, account_id) == {
        "basic": 8,
        "standard": 4,
        "deep": 3,
    }


async def test_a_bad_signature_or_a_wrong_amount_is_refused(
    client: AsyncClient, db_session: AsyncSession, catalogue: None,
    monkeypatch: pytest.MonkeyPatch, razorpay: RazorpayProvider,
) -> None:
    """A forged callback and an underpaid webhook both refuse to grant."""
    monkeypatch.setattr(razorpay_module.httpx, "AsyncClient", _FakeClient)

    body = await signup(client)
    headers = bearer(body["token"])
    account_id = body["account"]["id"]
    purchase_id = (
        await client.post(
            "/api/billing/checkout",
            json={"package_code": "pack_11"},
            headers=headers,
        )
    ).json()["purchase_id"]

    forged = await client.post(
        "/api/billing/verify",
        json={
            "purchase_id": purchase_id,
            "order_id": "order_test_1",
            "payment_id": "pay_test_2",
            "signature": "not-a-signature",
        },
        headers=headers,
    )
    assert forged.status_code == 400
    assert await get_balances(db_session, account_id) == {
        "basic": 3,
        "standard": 1,
        "deep": 1,
    }

    event = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test_3",
                        "order_id": "order_test_1",
                        "amount": 100,
                        "currency": "INR",
                    }
                }
            },
        }
    ).encode()
    unsigned = await client.post(
        "/api/billing/webhook",
        content=event,
        headers={"Content-Type": "application/json",
                 "X-Razorpay-Signature": "wrong"},
    )
    assert unsigned.status_code == 400

    signature = hmac.new(
        b"rzp_test_webhook", event, hashlib.sha256
    ).hexdigest()
    underpaid = await client.post(
        "/api/billing/webhook",
        content=event,
        headers={"Content-Type": "application/json",
                 "X-Razorpay-Signature": signature},
    )
    assert underpaid.status_code == 400
    assert (await db_session.scalar(select(Purchase))).status == "created"


def test_the_gateway_configuration_is_validated_at_startup() -> None:
    """A simulator outside development, or Razorpay without keys, is refused."""
    with pytest.raises(Exception):
        Settings(
            _env_file=None,
            PAYMENT_PROVIDER="dev",
            ENVIRONMENT="production",
        )
    with pytest.raises(Exception):
        Settings(
            _env_file=None,
            PAYMENT_PROVIDER="razorpay",
            ENVIRONMENT="production",
        )

    razorpay_settings = Settings(
        _env_file=None,
        PAYMENT_PROVIDER="razorpay",
        ENVIRONMENT="production",
        API_KEY="a-real-service-key",
        RAZORPAY_KEY_ID="key",
        RAZORPAY_KEY_SECRET="secret",
    )
    assert build_payment_provider(razorpay_settings).name == "razorpay"
    assert build_payment_provider(
        Settings(_env_file=None, PAYMENT_PROVIDER="disabled")
    ).enabled is False


async def test_the_development_gateway_produces_and_verifies_its_order() -> None:
    """The simulator's order id and signature are the only ones it accepts."""
    provider = DevPaymentProvider()
    order = await provider.create_order(
        purchase_id="p-1", amount_paise=1100, currency="INR"
    )
    assert order == PaymentOrder("dev", "dev_order_p-1", 1100, "INR")
    assert provider.supports_dev_pay is True
    assert provider.verify_payment(
        order_id=order.order_id, payment_id="x", signature="dev_signature"
    )
    assert not provider.verify_payment(
        order_id=order.order_id, payment_id="x", signature="nope"
    )
    assert not provider.verify_payment(
        order_id="order_1", payment_id="x", signature="dev_signature"
    )
