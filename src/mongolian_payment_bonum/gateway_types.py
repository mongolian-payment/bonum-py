"""Type definitions for the Bonum Gateway Merchant API.

These cover the full gateway surface (Bearer-token auth, web payment /
invoices, card tokenization, subscriptions, QR / deeplink and webhooks) and are
independent of the older PSP / Apple Pay types in :mod:`types`.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# =============================================================================
# Configuration
# =============================================================================


@dataclass
class BonumGatewayConfig:
    """Configuration for the Bonum Gateway clients.

    Attributes:
        base_url: API base URL. Test ``https://testapi.bonum.mn`` or
            production ``https://apis.bonum.mn``.
        app_secret: Merchant secret key (``APP_SECRET``), sent as
            ``Authorization: AppSecret <app_secret>``.
        terminal_id: Terminal ID created in the merchant portal
            (``X-TERMINAL-ID``).
        checksum_key: Merchant checksum key used to verify incoming webhook
            signatures. Only required for :func:`webhook.verify_webhook_checksum`.
        accept_language: Response language (``mn`` or ``en``). Defaults to ``mn``.
    """

    base_url: str
    app_secret: str
    terminal_id: str
    checksum_key: Optional[str] = None
    accept_language: str = "mn"


# =============================================================================
# Web payment / invoices
# =============================================================================


@dataclass
class InvoiceItem:
    """A line item shown on the Bonum payment interface."""

    title: str
    amount: float
    count: int
    image: Optional[str] = None
    remark: Optional[str] = None


@dataclass
class InvoiceExtra:
    """An extra input field collected from the payer.

    ``type`` is one of ``NUMBER | PHONE | EMAIL | TEXT | ALL``.
    """

    placeholder: str
    type: str
    required: bool


@dataclass
class CreateInvoiceInput:
    """Input for creating a web-payment invoice.

    Attributes:
        amount: Total payment amount (MNT).
        callback: Your webhook URL, called after payment.
        transaction_id: Your system's unique transaction ID.
        expires_in: Invoice lifetime in seconds (optional).
        providers: Restrict to specific providers (optional).
        items: Line items shown on the payment interface (optional).
        extras: Extra input fields collected from the payer (optional).
    """

    amount: float
    callback: str
    transaction_id: str
    expires_in: Optional[int] = None
    providers: Optional[List[str]] = None
    items: Optional[List[InvoiceItem]] = None
    extras: Optional[List[InvoiceExtra]] = None


@dataclass
class InvoiceResponse:
    """Response from creating an invoice."""

    invoice_id: str
    follow_up_link: str


# =============================================================================
# Card tokenization
# =============================================================================


@dataclass
class TokenizePayment:
    """One-off payment to charge while tokenizing a card."""

    amount: float


@dataclass
class TokenizeSubscription:
    """Subscription linkage applied while tokenizing a card."""

    plan_id: int
    cycle_value: Optional[str] = None
    cycles: Optional[int] = None
    pay_now: Optional[bool] = None
    cust_email: Optional[str] = None


@dataclass
class RequestCardTokenInput:
    """Input for requesting a card tokenization."""

    callback: str
    transaction_id: str
    payment: Optional[TokenizePayment] = None
    subscription: Optional[TokenizeSubscription] = None
    items: Optional[List[InvoiceItem]] = None


@dataclass
class RequestCardTokenResponse:
    """Response from requesting a card tokenization."""

    follow_up_link: str
    id: str


@dataclass
class PurchaseInput:
    """Input for charging a stored card token."""

    card_token: str
    amount: float
    transaction_id: str
    currency: str = "MNT"


@dataclass
class PurchaseResponse:
    """Result of a token purchase.

    Attributes:
        http_status: HTTP status (200 = success, 201 = queued, 400 = declined).
        error_code: Internal Bonum status code. Do not show to users.
        raw: Raw response body.
    """

    http_status: int
    error_code: Optional[str]
    raw: Any


# =============================================================================
# Subscriptions
# =============================================================================


@dataclass
class PaymentPlan:
    """A merchant payment plan."""

    plan_id: int
    name: str
    recurring_type: str
    amount: float
    status: str
    retry_count: int


@dataclass
class SubscribeInput:
    """Input for subscribing a stored card token to a plan.

    Attributes:
        card_token: The card token (sent as ``X-CARD-TOKEN``).
        plan_id: Plan ID to subscribe to.
        cycle_value: Cycle value, interpreted by the plan's recurring type:
            WEEKLY 1-7 (Mon=1 … Sun=7), MONTHLY 1-31 (day of month),
            YEARLY 1-366 (day of year).
        cycles: Number of cycles; ``None`` to continue until cancelled.
        pay_now: Charge the first cycle immediately.
        cust_email: Customer email.
    """

    card_token: str
    plan_id: int
    cycle_value: int
    cycles: Optional[int] = None
    pay_now: Optional[bool] = None
    cust_email: Optional[str] = None


# =============================================================================
# QR / deeplink
# =============================================================================


@dataclass
class CreateQrInput:
    """Input for creating a QR payment."""

    amount: float
    transaction_id: str
    expires_in: Optional[int] = None


@dataclass
class QrLink:
    """A bank deeplink for a QR payment."""

    name: str
    link: str
    logo: Optional[str] = None
    app_store_id: Optional[str] = None
    android_package_name: Optional[str] = None


@dataclass
class QrResponse:
    """Response from creating a QR payment."""

    invoice_id: str
    qr_code: str
    qr_image: str
    links: List[QrLink] = field(default_factory=list)


@dataclass
class PayQrInput:
    """Input for paying a scanned QPay QR with a stored card token."""

    card_token: str
    qr_code: str
    transaction_id: str


# =============================================================================
# Webhooks
# =============================================================================


@dataclass
class WebhookEvent:
    """A parsed Bonum webhook event.

    Attributes:
        type: Event type (``PAYMENT`` | ``CARD-TOKEN`` | ``SUBSCRIPTION-PAYMENT``).
        status: Delivery status (``SUCCESS`` | ``FAILED``).
        message: Optional message.
        body: Type-specific payload.
    """

    type: str
    status: str
    message: str
    body: Dict[str, Any]
