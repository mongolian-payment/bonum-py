"""Environment-based configuration loader for the Bonum Gateway SDK."""

import os

from .gateway_types import BonumGatewayConfig


def load_gateway_config_from_env() -> BonumGatewayConfig:
    """Load Bonum Gateway configuration from environment variables.

    Required:
        BONUM_GATEWAY_BASE_URL      - API base URL (test/prod).
        BONUM_APP_SECRET            - Merchant secret key.
        BONUM_TERMINAL_ID           - Terminal ID from the merchant portal.

    Optional:
        BONUM_MERCHANT_CHECKSUM_KEY - Webhook checksum key.
        BONUM_ACCEPT_LANGUAGE       - ``mn`` or ``en`` (default ``mn``).

    Secrets must never be hard-coded — always supply them via the environment
    or a secrets vault.

    Returns:
        A populated :class:`BonumGatewayConfig`.

    Raises:
        ValueError: If any required variable is missing.
    """
    base_url = os.environ.get("BONUM_GATEWAY_BASE_URL")
    app_secret = os.environ.get("BONUM_APP_SECRET")
    terminal_id = os.environ.get("BONUM_TERMINAL_ID")
    checksum_key = os.environ.get("BONUM_MERCHANT_CHECKSUM_KEY")
    accept_language = os.environ.get("BONUM_ACCEPT_LANGUAGE", "mn")

    if not base_url:
        raise ValueError("Missing environment variable: BONUM_GATEWAY_BASE_URL")
    if not app_secret:
        raise ValueError("Missing environment variable: BONUM_APP_SECRET")
    if not terminal_id:
        raise ValueError("Missing environment variable: BONUM_TERMINAL_ID")

    if accept_language not in ("mn", "en"):
        accept_language = "mn"

    return BonumGatewayConfig(
        base_url=base_url,
        app_secret=app_secret,
        terminal_id=terminal_id,
        checksum_key=checksum_key,
        accept_language=accept_language,
    )
