"""Bonum payment SDK for Python.

Two clients are provided:

* :class:`BonumClient` / :class:`AsyncBonumClient` — PSP card processing
  (Apple Pay, Google Pay, direct tokens) on ``psp.bonum.mn``.
* :class:`BonumGatewayClient` / :class:`AsyncBonumGatewayClient` — the full
  Bonum Gateway Merchant API (invoices, card tokenization, subscriptions,
  QR / deeplink) on ``testapi.bonum.mn`` / ``apis.bonum.mn``.
"""

from .client import AsyncBonumClient, BonumClient
from .config import load_config_from_env
from .errors import BonumError
from .gateway_client import AsyncBonumGatewayClient, BonumGatewayClient
from .gateway_config import load_gateway_config_from_env
from .gateway_types import (
    BonumGatewayConfig,
    CreateInvoiceInput,
    CreateQrInput,
    InvoiceExtra,
    InvoiceItem,
    InvoiceResponse,
    PayQrInput,
    PaymentPlan,
    PurchaseInput,
    PurchaseResponse,
    QrLink,
    QrResponse,
    RequestCardTokenInput,
    RequestCardTokenResponse,
    SubscribeInput,
    TokenizePayment,
    TokenizeSubscription,
    WebhookEvent,
)
from .types import (
    BonumConfig,
    MerchantValidateInput,
    PaymentLogEntry,
    PaymentProcessResponse,
    ProcessGooglePayInput,
    ProcessPaymentInput,
)
from .webhook import (
    compute_webhook_checksum,
    parse_webhook_event,
    verify_webhook_checksum,
)

__all__ = [
    # PSP client
    "BonumClient",
    "AsyncBonumClient",
    "load_config_from_env",
    "BonumConfig",
    "ProcessPaymentInput",
    "ProcessGooglePayInput",
    "MerchantValidateInput",
    "PaymentProcessResponse",
    "PaymentLogEntry",
    # Gateway client
    "BonumGatewayClient",
    "AsyncBonumGatewayClient",
    "load_gateway_config_from_env",
    "BonumGatewayConfig",
    "CreateInvoiceInput",
    "InvoiceResponse",
    "InvoiceItem",
    "InvoiceExtra",
    "RequestCardTokenInput",
    "RequestCardTokenResponse",
    "TokenizePayment",
    "TokenizeSubscription",
    "PurchaseInput",
    "PurchaseResponse",
    "PaymentPlan",
    "SubscribeInput",
    "CreateQrInput",
    "QrResponse",
    "QrLink",
    "PayQrInput",
    "WebhookEvent",
    # Webhook helpers
    "compute_webhook_checksum",
    "verify_webhook_checksum",
    "parse_webhook_event",
    # Shared error
    "BonumError",
]
