"""Bonum PSP payment client implementations (sync and async)."""

import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from .errors import BonumError
from .types import (
    BonumConfig,
    MerchantValidateInput,
    PaymentLogEntry,
    PaymentProcessResponse,
    ProcessGooglePayInput,
    ProcessPaymentInput,
)


class BonumClient:
    """Bonum PSP payment client (synchronous).

    Handles card payment processing via Apple Pay, Google Pay, and direct tokens.

    Example::

        from mongolian_payment_bonum import BonumClient, BonumConfig

        client = BonumClient(BonumConfig(
            endpoint="https://psp.bonum.mn",
            merchant_key="your-merchant-key",
        ))

        result = client.process_payment(ProcessPaymentInput(
            token="payment-token",
            order_id="ORDER-001",
        ))

        logs = client.get_payment_log("ORDER-001")
    """

    def __init__(self, config: BonumConfig) -> None:
        if not config.endpoint:
            raise ValueError("BonumClient: endpoint is required")
        if not config.merchant_key:
            raise ValueError("BonumClient: merchant_key is required")

        self._endpoint = re.sub(r"/+$", "", config.endpoint)
        self._merchant_key = config.merchant_key
        self._client = httpx.Client()

    # ── Public API ──

    def process_payment(
        self, input: ProcessPaymentInput
    ) -> PaymentProcessResponse:
        """Process a payment using a payment token (Apple Pay or card token).

        Args:
            input: Payment token and order ID.

        Returns:
            Payment processing result.
        """
        body: Dict[str, Any] = {
            "token": input.token,
            "orderId": input.order_id,
        }

        raw = self._request("POST", "/api/payment/process", body)
        return self._map_payment_response(raw)

    def process_google_pay(
        self, input: ProcessGooglePayInput
    ) -> PaymentProcessResponse:
        """Process a Google Pay payment.

        Args:
            input: Google Pay token, order ID, amount, and currency.

        Returns:
            Payment processing result.
        """
        body: Dict[str, Any] = {
            "token": input.token,
            "order_id": input.order_id,
            "amount": str(input.amount),
            "currency_code": input.currency_code,
        }

        raw = self._request("POST", "/api/payment/process/google", body)
        return self._map_payment_response(raw)

    def validate_merchant(self, input: MerchantValidateInput) -> Any:
        """Validate merchant session for Apple Pay.

        Args:
            input: Apple Pay validation URL.

        Returns:
            Merchant session object.
        """
        body: Dict[str, Any] = {
            "validationURL": input.validation_url,
        }

        return self._request("POST", "/api/merchant/validate", body)

    def get_payment_log(self, order_id: str) -> List[PaymentLogEntry]:
        """Get payment log entries for an order.

        Args:
            order_id: The order ID to look up.

        Returns:
            List of payment log entries.
        """
        path = f"/api/payment-log/read?order_id={quote(order_id)}"
        raw = self._request("GET", path)

        return [self._map_payment_log_entry(entry) for entry in raw]

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> "BonumClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    # ── Private helpers ──

    def _request(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Send an HTTP request to the Bonum PSP API."""
        url = f"{self._endpoint}{path}"
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "x-merchant-key": self._merchant_key,
        }

        try:
            res = self._client.request(
                method,
                url,
                json=body,
                headers=headers,
            )
        except httpx.HTTPError as exc:
            raise BonumError(
                f"Network error calling {method} {path}: {exc}"
            ) from exc

        content_type = res.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                response_body = res.json()
            except Exception:
                raise BonumError(
                    f"Invalid JSON response from {method} {path}",
                    status_code=res.status_code,
                )
        else:
            response_body = res.text

        if res.status_code < 200 or res.status_code >= 300:
            raise BonumError(
                f"Bonum API error: {method} {path} ({res.status_code})",
                status_code=res.status_code,
                response=response_body,
            )

        return response_body

    @staticmethod
    def _map_payment_response(wire: Dict[str, Any]) -> PaymentProcessResponse:
        return PaymentProcessResponse(
            success=wire.get("success", False),
            status_code=wire.get("status_code", ""),
            order_id=wire.get("orderId", ""),
            desc=wire.get("desc", ""),
        )

    @staticmethod
    def _map_payment_log_entry(wire: Dict[str, Any]) -> PaymentLogEntry:
        return PaymentLogEntry(
            merchant_order_id=wire.get("merchant_order_id", ""),
            amount=wire.get("amount", 0),
            success=wire.get("success", False),
            created_at=wire.get("createdAt", ""),
        )


class AsyncBonumClient:
    """Bonum PSP payment client (asynchronous).

    Handles card payment processing via Apple Pay, Google Pay, and direct tokens.

    Example::

        import asyncio
        from mongolian_payment_bonum import AsyncBonumClient, BonumConfig

        async def main():
            async with AsyncBonumClient(BonumConfig(
                endpoint="https://psp.bonum.mn",
                merchant_key="your-merchant-key",
            )) as client:
                result = await client.process_payment(ProcessPaymentInput(
                    token="payment-token",
                    order_id="ORDER-001",
                ))

        asyncio.run(main())
    """

    def __init__(self, config: BonumConfig) -> None:
        if not config.endpoint:
            raise ValueError("AsyncBonumClient: endpoint is required")
        if not config.merchant_key:
            raise ValueError("AsyncBonumClient: merchant_key is required")

        self._endpoint = re.sub(r"/+$", "", config.endpoint)
        self._merchant_key = config.merchant_key
        self._client = httpx.AsyncClient()

    # ── Public API ──

    async def process_payment(
        self, input: ProcessPaymentInput
    ) -> PaymentProcessResponse:
        """Process a payment using a payment token (Apple Pay or card token).

        Args:
            input: Payment token and order ID.

        Returns:
            Payment processing result.
        """
        body: Dict[str, Any] = {
            "token": input.token,
            "orderId": input.order_id,
        }

        raw = await self._request("POST", "/api/payment/process", body)
        return self._map_payment_response(raw)

    async def process_google_pay(
        self, input: ProcessGooglePayInput
    ) -> PaymentProcessResponse:
        """Process a Google Pay payment.

        Args:
            input: Google Pay token, order ID, amount, and currency.

        Returns:
            Payment processing result.
        """
        body: Dict[str, Any] = {
            "token": input.token,
            "order_id": input.order_id,
            "amount": str(input.amount),
            "currency_code": input.currency_code,
        }

        raw = await self._request("POST", "/api/payment/process/google", body)
        return self._map_payment_response(raw)

    async def validate_merchant(self, input: MerchantValidateInput) -> Any:
        """Validate merchant session for Apple Pay.

        Args:
            input: Apple Pay validation URL.

        Returns:
            Merchant session object.
        """
        body: Dict[str, Any] = {
            "validationURL": input.validation_url,
        }

        return await self._request("POST", "/api/merchant/validate", body)

    async def get_payment_log(self, order_id: str) -> List[PaymentLogEntry]:
        """Get payment log entries for an order.

        Args:
            order_id: The order ID to look up.

        Returns:
            List of payment log entries.
        """
        path = f"/api/payment-log/read?order_id={quote(order_id)}"
        raw = await self._request("GET", path)

        return [self._map_payment_log_entry(entry) for entry in raw]

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    async def __aenter__(self) -> "AsyncBonumClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()

    # ── Private helpers ──

    async def _request(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Send an HTTP request to the Bonum PSP API."""
        url = f"{self._endpoint}{path}"
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "x-merchant-key": self._merchant_key,
        }

        try:
            res = await self._client.request(
                method,
                url,
                json=body,
                headers=headers,
            )
        except httpx.HTTPError as exc:
            raise BonumError(
                f"Network error calling {method} {path}: {exc}"
            ) from exc

        content_type = res.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                response_body = res.json()
            except Exception:
                raise BonumError(
                    f"Invalid JSON response from {method} {path}",
                    status_code=res.status_code,
                )
        else:
            response_body = res.text

        if res.status_code < 200 or res.status_code >= 300:
            raise BonumError(
                f"Bonum API error: {method} {path} ({res.status_code})",
                status_code=res.status_code,
                response=response_body,
            )

        return response_body

    @staticmethod
    def _map_payment_response(wire: Dict[str, Any]) -> PaymentProcessResponse:
        return PaymentProcessResponse(
            success=wire.get("success", False),
            status_code=wire.get("status_code", ""),
            order_id=wire.get("orderId", ""),
            desc=wire.get("desc", ""),
        )

    @staticmethod
    def _map_payment_log_entry(wire: Dict[str, Any]) -> PaymentLogEntry:
        return PaymentLogEntry(
            merchant_order_id=wire.get("merchant_order_id", ""),
            amount=wire.get("amount", 0),
            success=wire.get("success", False),
            created_at=wire.get("createdAt", ""),
        )
