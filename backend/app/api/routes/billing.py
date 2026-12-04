"""Package catalogue, checkout, verification and the Razorpay webhook.

Credits are granted in exactly one place, :func:`fulfil_purchase`, behind a
conditional update. Both the browser's verify callback and the gateway's
webhook can arrive, and either can arrive twice; only the first one grants.
"""

from fastapi import APIRouter, Header, Request, status

from app.api.dependencies import AccountUser, DbSession
from app.api.errors import (
    PaymentConfigurationError,
    PaymentVerificationError,
    PurchaseNotFoundError,
    PurchaseStateError,
    PurchaseUnavailableError,
)
from app.api.schemas.billing import (
    CheckoutRequest,
    CheckoutResponse,
    CheckoutStatusResponse,
    PackageModel,
    PackagesResponse,
    PurchaseModel,
    PurchaseResponse,
    PurchasesResponse,
    VerifyPaymentRequest,
    WebhookResponse,
)
from app.config import get_settings
from app.integrations.payments.base import PaymentProvider
from app.integrations.payments.factory import get_payment_provider
from app.services.billing import purchases as purchase_service
from app.services.billing.credits import get_balances
from app.services.billing.packages import (
    get_package,
    list_packages,
    package_payload,
    unit_prices,
)
from app.utils.logger import logger

router = APIRouter(tags=["Billing"])

settings = get_settings()


def _provider() -> PaymentProvider:
    """The configured gateway, or a 503 if it cannot be built."""
    try:
        return get_payment_provider()
    except PaymentConfigurationError:
        raise
    except Exception as exc:  # pragma: no cover - misconfiguration only
        raise PaymentConfigurationError(str(exc)) from exc


@router.get(
    "/api/billing/packages",
    response_model=PackagesResponse,
    summary="The public pack catalogue, unit prices and whether buying works",
)
async def list_package_catalogue(db: DbSession) -> PackagesResponse:
    """The pricing page needs no account to render this."""
    packages = await list_packages(db)
    provider = _provider()
    return PackagesResponse(
        packages=[PackageModel(**package_payload(p)) for p in packages],
        unit_prices=unit_prices(),
        payments_enabled=provider.enabled
        and any(p.kind == "paid" for p in packages),
    )


@router.get(
    "/api/billing/status",
    response_model=CheckoutStatusResponse,
    summary="Whether buying is possible here, and with which gateway",
)
async def checkout_status() -> CheckoutStatusResponse:
    """Lets the UI hide the buy button instead of failing a checkout."""
    provider = _provider()
    return CheckoutStatusResponse(
        payments_enabled=provider.enabled,
        provider=provider.name,
        currency=settings.PAYMENT_CURRENCY,
        supports_dev_pay=provider.supports_dev_pay,
    )


@router.post(
    "/api/billing/checkout",
    response_model=CheckoutResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a purchase and the gateway order for one pack",
)
async def checkout(
    payload: CheckoutRequest, db: DbSession, auth: AccountUser
) -> CheckoutResponse:
    """Record the purchase, then open its order at the gateway."""
    assert auth.account is not None
    provider = _provider()
    if not provider.enabled:
        raise PaymentConfigurationError("buying credits is disabled here")

    package = await get_package(db, payload.package_code)
    if package is None or not package.active or package.kind != "paid":
        # The starter pack is never purchasable: it is granted once at signup.
        raise PurchaseUnavailableError(
            "this pack is not available for purchase",
            {"package_code": payload.package_code},
        )

    purchase_id = purchase_service.new_purchase_id()
    order = await provider.create_order(
        purchase_id=purchase_id,
        amount_paise=package.price_paise,
        currency=package.currency,
    )
    purchase = await purchase_service.create_purchase(
        db,
        purchase_id=purchase_id,
        account_id=auth.account.id,
        package=package,
        provider=provider.name,
        order_id=order.order_id,
    )
    await db.commit()

    return CheckoutResponse(
        purchase_id=purchase.id,
        package=PackageModel(**package_payload(package)),
        order=order.to_payload(),
        amount_paise=purchase.amount_paise,
        currency=purchase.currency,
        checkout_ready=True,
    )


@router.post(
    "/api/billing/verify",
    response_model=PurchaseResponse,
    summary="Verify a checkout callback and grant the credits once",
)
async def verify_payment(
    payload: VerifyPaymentRequest, db: DbSession, auth: AccountUser
) -> PurchaseResponse:
    """Verify the checkout signature and grant the credits exactly once."""
    assert auth.account is not None
    purchase = await purchase_service.get_purchase(db, payload.purchase_id)
    if purchase is None or purchase.account_id != auth.account.id:
        raise PurchaseNotFoundError(payload.purchase_id)

    if purchase.status == "failed":
        raise PurchaseStateError(purchase.id, purchase.status)
    if payload.order_id != purchase.provider_order_id:
        raise PaymentVerificationError("the order does not match this purchase")

    provider = _provider()
    if purchase.status == "created":
        if not provider.verify_payment(
            order_id=payload.order_id,
            payment_id=payload.payment_id,
            signature=payload.signature,
        ):
            raise PaymentVerificationError("the signature is not valid")

    was_created = purchase.status == "created"
    fulfilled = await purchase_service.fulfil_purchase(
        db,
        purchase=purchase,
        payment_id=payload.payment_id,
        reference=purchase.id,
    )
    await db.commit()
    await db.refresh(purchase)

    return PurchaseResponse(
        purchase=PurchaseModel(**purchase_service.purchase_payload(purchase)),
        balances=await get_balances(db, purchase.account_id),
        credits_granted=purchase.credits if fulfilled and was_created else {},
    )


@router.post(
    "/api/billing/webhook",
    response_model=WebhookResponse,
    summary="Gateway webhook: the same fulfilment path, verified over the raw body",
)
async def payment_webhook(
    request: Request,
    db: DbSession,
    signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
) -> WebhookResponse:
    """Fulfil a purchase from a verified webhook.

    The raw body is verified before anything else: re-serialising JSON would
    change the bytes the signature covers. An event this route cannot use
    answers 200 so the gateway stops retrying it. A bad signature, or an amount
    or currency that does not match the purchase, is refused with a 400 so the
    gateway's delivery log shows the failure.
    """
    body = await request.body()
    provider = _provider()
    event = provider.verify_webhook(body=body, signature=signature or "")
    if event is None:
        raise PaymentVerificationError("the webhook signature is not valid")

    event_type = str(event.get("event") or "")
    if event_type not in {"payment.captured", "payment.authorized", "order.paid"}:
        logger.info(f"Ignoring Razorpay webhook event '{event_type}'.")
        return WebhookResponse(status="ignored")

    entity = _payment_entity(event)
    order_id = entity.get("order_id")
    payment_id = entity.get("id")
    if not order_id or not payment_id:
        logger.warning("Razorpay webhook carried no order or payment id.")
        return WebhookResponse(status="ignored")

    purchase = await purchase_service.get_purchase_by_order_id(db, str(order_id))
    if purchase is None:
        logger.warning(f"Razorpay webhook named unknown order {order_id}.")
        return WebhookResponse(status="ignored")

    amount = entity.get("amount")
    currency = entity.get("currency")
    if amount is not None and int(amount) != purchase.amount_paise:
        raise PaymentVerificationError("the paid amount does not match the pack")
    if currency is not None and str(currency) != purchase.currency:
        raise PaymentVerificationError("the paid currency does not match the pack")

    fulfilled = await purchase_service.fulfil_purchase(
        db,
        purchase=purchase,
        payment_id=str(payment_id),
        reference=str(payment_id),
    )
    await db.commit()

    return WebhookResponse(
        status="fulfilled" if fulfilled else "already_paid",
        purchase_id=purchase.id,
    )


@router.post(
    "/api/billing/purchases/{purchase_id}/dev-pay",
    response_model=PurchaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Settle a purchase without a gateway (development only)",
)
async def dev_pay(
    purchase_id: str, db: DbSession, auth: AccountUser
) -> PurchaseResponse:
    """Settle a pack with the development simulator.

    Answers 404 in every other environment, so the endpoint simply does not
    exist where a real payment is required.
    """
    assert auth.account is not None
    provider = _provider()
    if not provider.supports_dev_pay:
        raise PurchaseNotFoundError(purchase_id)

    purchase = await purchase_service.get_purchase(db, purchase_id)
    if purchase is None or purchase.account_id != auth.account.id:
        raise PurchaseNotFoundError(purchase_id)
    if purchase.status == "failed":
        raise PurchaseStateError(purchase.id, purchase.status)

    payment_id = f"dev_payment_{purchase.id}"
    was_created = purchase.status == "created"
    fulfilled = await purchase_service.fulfil_purchase(
        db,
        purchase=purchase,
        payment_id=payment_id,
        reference=purchase.id,
    )
    await db.commit()
    await db.refresh(purchase)

    return PurchaseResponse(
        purchase=PurchaseModel(**purchase_service.purchase_payload(purchase)),
        balances=await get_balances(db, purchase.account_id),
        credits_granted=purchase.credits if fulfilled and was_created else {},
    )


@router.get(
    "/api/billing/purchases",
    response_model=PurchasesResponse,
    summary="The signed-in account's purchase history",
)
async def list_purchases(db: DbSession, auth: AccountUser) -> PurchasesResponse:
    assert auth.account is not None
    purchases = await purchase_service.list_purchases(db, auth.account.id)
    return PurchasesResponse(
        total=len(purchases),
        purchases=[
            PurchaseModel(**purchase_service.purchase_payload(p))
            for p in purchases
        ],
    )


def _payment_entity(event: dict) -> dict:
    """Pull the payment entity out of a Razorpay webhook payload."""
    payload = event.get("payload") or {}
    for name in ("payment", "order"):
        section = payload.get(name) or {}
        entity = section.get("entity") or {}
        if isinstance(entity, dict):
            return entity
    return {}

