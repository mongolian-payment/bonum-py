"""Environment-based configuration loader for Bonum PSP SDK."""

import os

from .types import BonumConfig


def load_config_from_env() -> BonumConfig:
    """Load Bonum PSP configuration from environment variables.

    Required environment variables:
        BONUM_ENDPOINT     - Bonum PSP API base URL.
        BONUM_MERCHANT_KEY - Merchant key provided by Bonum PSP.

    Returns:
        A populated BonumConfig instance.

    Raises:
        ValueError: If any required variable is missing.
    """
    endpoint = os.environ.get("BONUM_ENDPOINT")
    merchant_key = os.environ.get("BONUM_MERCHANT_KEY")

    if not endpoint:
        raise ValueError("Missing environment variable: BONUM_ENDPOINT")
    if not merchant_key:
        raise ValueError("Missing environment variable: BONUM_MERCHANT_KEY")

    return BonumConfig(endpoint=endpoint, merchant_key=merchant_key)
