"""Type definitions for the Bonum PSP payment SDK."""

from dataclasses import dataclass


# =============================================================================
# Configuration
# =============================================================================


@dataclass
class BonumConfig:
    """Configuration for the BonumClient.

    Attributes:
        endpoint: API endpoint (e.g. "https://psp.bonum.mn" or "https://testpsp.bonum.mn").
        merchant_key: Merchant key provided by Bonum PSP.
    """

    endpoint: str
    merchant_key: str


# =============================================================================
# Payment Processing
# =============================================================================


@dataclass
class ProcessPaymentInput:
    """Input for processing a payment (Apple Pay / card token).

    Attributes:
        token: Payment token from the payment authorization.
        order_id: Merchant order ID.
    """

    token: str
    order_id: str


@dataclass
class ProcessGooglePayInput:
    """Input for processing a Google Pay payment.

    Attributes:
        token: Encrypted Google Pay token.
        order_id: Merchant order ID.
        amount: Payment amount.
        currency_code: Currency code (e.g. "MNT", "USD").
    """

    token: str
    order_id: str
    amount: float
    currency_code: str


@dataclass
class PaymentProcessResponse:
    """Response from payment processing.

    Attributes:
        success: Whether the payment was successful.
        status_code: Status code.
        order_id: Order ID.
        desc: Description.
    """

    success: bool
    status_code: str
    order_id: str
    desc: str


# =============================================================================
# Merchant Validation (Apple Pay)
# =============================================================================


@dataclass
class MerchantValidateInput:
    """Input for Apple Pay merchant validation.

    Attributes:
        validation_url: Apple Pay validation URL from the payment session event.
    """

    validation_url: str


# =============================================================================
# Payment Log
# =============================================================================


@dataclass
class PaymentLogEntry:
    """A single payment log entry.

    Attributes:
        merchant_order_id: Merchant order ID.
        amount: Payment amount.
        success: Whether the payment was successful.
        created_at: Timestamp when the log entry was created.
    """

    merchant_order_id: str
    amount: float
    success: bool
    created_at: str
