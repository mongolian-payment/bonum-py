"""Bonum webhook checksum verification helpers."""

import hashlib
import hmac
import json
from typing import Optional, Union

from .gateway_types import WebhookEvent


def compute_webhook_checksum(raw_body: Union[str, bytes], checksum_key: str) -> str:
    """Compute the Bonum webhook checksum for a raw request body.

    Bonum signs webhook deliveries with ``HmacSHA256(raw_body, checksum_key)``,
    hex-encoded, where ``raw_body`` is the compact (no whitespace) JSON exactly
    as sent. Compute the checksum over the raw bytes you received — do not
    re-serialize the parsed object, as key ordering / spacing may differ.

    Args:
        raw_body: The raw request body as received (str or bytes).
        checksum_key: Your ``MERCHANT_CHECKSUM_KEY``.

    Returns:
        Lowercase hex HMAC-SHA256 digest.
    """
    body_bytes = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body
    return hmac.new(
        checksum_key.encode("utf-8"), body_bytes, hashlib.sha256
    ).hexdigest()


def verify_webhook_checksum(
    raw_body: Union[str, bytes],
    checksum_header: Optional[str],
    checksum_key: str,
) -> bool:
    """Verify an incoming Bonum webhook against its ``x-checksum-v2`` header.

    Uses a constant-time comparison to avoid timing attacks.

    Args:
        raw_body: The raw request body as received.
        checksum_header: The ``x-checksum-v2`` header value.
        checksum_key: Your ``MERCHANT_CHECKSUM_KEY``.

    Returns:
        ``True`` if the checksum matches.
    """
    if not checksum_header:
        return False
    expected = compute_webhook_checksum(raw_body, checksum_key)
    return hmac.compare_digest(expected, checksum_header)


def parse_webhook_event(raw_body: Union[str, bytes]) -> WebhookEvent:
    """Parse a verified webhook body into a :class:`WebhookEvent`.

    This does NOT verify the checksum — call :func:`verify_webhook_checksum`
    first.

    Args:
        raw_body: The raw request body (str or bytes).

    Returns:
        The parsed event.
    """
    data = json.loads(raw_body)
    return WebhookEvent(
        type=data.get("type", ""),
        status=data.get("status", ""),
        message=data.get("message", ""),
        body=data.get("body", {}),
    )
