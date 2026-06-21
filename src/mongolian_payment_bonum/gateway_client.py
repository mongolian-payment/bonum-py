"""Bonum Gateway Merchant API clients (sync and async).

Provides :class:`BonumGatewayClient` and :class:`AsyncBonumGatewayClient`
covering the full gateway surface: Bearer-token authentication (with automatic
refresh), web-payment invoices, card tokenization, subscriptions and
QR / deeplink payments. For Apple Pay / Google Pay PSP processing use the
separate :class:`BonumClient`.
"""

import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from .errors import BonumError
from .gateway_types import (
    BonumGatewayConfig,
    CreateInvoiceInput,
    CreateQrInput,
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
)

_TOKEN_MARGIN_SECONDS = 60


# ---------------------------------------------------------------------------
# Wire builders / mappers (private)
# ---------------------------------------------------------------------------


def _build_invoice_body(input_: CreateInvoiceInput) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "amount": input_.amount,
        "callback": input_.callback,
        "transactionId": input_.transaction_id,
    }
    if input_.expires_in is not None:
        body["expiresIn"] = input_.expires_in
    if input_.providers is not None:
        body["providers"] = input_.providers
    if input_.items is not None:
        body["items"] = [_item_to_wire(i) for i in input_.items]
    if input_.extras is not None:
        body["extras"] = [
            {"placeholder": e.placeholder, "type": e.type, "required": e.required}
            for e in input_.extras
        ]
    return body


def _item_to_wire(item: Any) -> Dict[str, Any]:
    wire: Dict[str, Any] = {
        "title": item.title,
        "amount": item.amount,
        "count": item.count,
    }
    if item.image is not None:
        wire["image"] = item.image
    if item.remark is not None:
        wire["remark"] = item.remark
    return wire


def _build_tokenize_body(input_: RequestCardTokenInput) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "callback": input_.callback,
        "transactionId": input_.transaction_id,
    }
    if input_.payment is not None:
        body["payment"] = {"amount": input_.payment.amount}
    if input_.subscription is not None:
        sub = input_.subscription
        sub_wire: Dict[str, Any] = {"planId": sub.plan_id}
        if sub.cycle_value is not None:
            sub_wire["cycleValue"] = sub.cycle_value
        if sub.cycles is not None:
            sub_wire["cycles"] = sub.cycles
        if sub.pay_now is not None:
            sub_wire["payNow"] = sub.pay_now
        if sub.cust_email is not None:
            sub_wire["custEmail"] = sub.cust_email
        body["subscription"] = sub_wire
    if input_.items is not None:
        body["items"] = [_item_to_wire(i) for i in input_.items]
    return body


def _build_subscribe_body(input_: SubscribeInput) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "planId": input_.plan_id,
        "cycleValue": input_.cycle_value,
    }
    if input_.cycles is not None:
        body["cycles"] = input_.cycles
    if input_.pay_now is not None:
        body["payNow"] = input_.pay_now
    if input_.cust_email is not None:
        body["custEmail"] = input_.cust_email
    return body


def _map_payment_plan(wire: Dict[str, Any]) -> PaymentPlan:
    return PaymentPlan(
        plan_id=wire["planId"],
        name=wire["name"],
        recurring_type=wire["recurringType"],
        amount=wire["amount"],
        status=wire["status"],
        retry_count=wire.get("retryCount", 0),
    )


def _map_qr_response(wire: Dict[str, Any]) -> QrResponse:
    data = wire.get("data", {})
    return QrResponse(
        invoice_id=data["invoiceId"],
        qr_code=data["qrCode"],
        qr_image=data["qrImage"],
        links=[
            QrLink(
                name=link["name"],
                link=link["link"],
                logo=link.get("logo"),
                app_store_id=link.get("appStoreId"),
                android_package_name=link.get("androidPackageName"),
            )
            for link in data.get("links", [])
        ],
    )


# ---------------------------------------------------------------------------
# Token store
# ---------------------------------------------------------------------------


class _TokenStore:
    """Shared token state for both sync and async clients."""

    def __init__(self) -> None:
        self._access_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self._token_expires_at: float = 0.0
        self._refresh_expires_at: float = 0.0

    def _set_tokens(self, data: Dict[str, Any]) -> None:
        self._access_token = data["accessToken"]
        self._refresh_token = data["refreshToken"]
        now = time.time()
        self._token_expires_at = now + data["expiresIn"] - _TOKEN_MARGIN_SECONDS
        self._refresh_expires_at = (
            now + data["refreshExpiresIn"] - _TOKEN_MARGIN_SECONDS
        )

    def _token_valid(self) -> bool:
        return bool(self._access_token and time.time() < self._token_expires_at)

    def _refresh_valid(self) -> bool:
        return bool(self._refresh_token and time.time() < self._refresh_expires_at)


# ---------------------------------------------------------------------------
# Sync client
# ---------------------------------------------------------------------------


class BonumGatewayClient(_TokenStore):
    """Synchronous Bonum Gateway Merchant API client.

    Example::

        from mongolian_payment_bonum import BonumGatewayClient, BonumGatewayConfig

        client = BonumGatewayClient(BonumGatewayConfig(
            base_url="https://testapi.bonum.mn",
            app_secret="...",
            terminal_id="YOUR_TERMINAL_ID",
        ))
        invoice = client.create_invoice(CreateInvoiceInput(
            amount=1000,
            callback="https://your-domain.com/webhook",
            transaction_id="ORDER-123",
        ))
    """

    def __init__(self, config: BonumGatewayConfig) -> None:
        super().__init__()
        if not config.base_url:
            raise ValueError("BonumGatewayClient: base_url is required")
        if not config.app_secret:
            raise ValueError("BonumGatewayClient: app_secret is required")
        if not config.terminal_id:
            raise ValueError("BonumGatewayClient: terminal_id is required")
        self.config = config
        self._base_url = re.sub(r"/+$", "", config.base_url)
        self._client = httpx.Client()

    # -- Auth ---------------------------------------------------------------

    def _auth(self) -> str:
        if self._token_valid():
            return self._access_token  # type: ignore[return-value]
        if self._refresh_valid():
            return self._refresh()
        return self._login()

    def _login(self) -> str:
        res = self._client.get(
            f"{self._base_url}/bonum-gateway/ecommerce/auth/create",
            headers={
                "Authorization": f"AppSecret {self.config.app_secret}",
                "X-TERMINAL-ID": self.config.terminal_id,
            },
        )
        if res.status_code >= 400:
            raise BonumError(
                f"Bonum Gateway auth failed ({res.status_code})",
                status_code=res.status_code,
                response=res.text,
            )
        self._set_tokens(res.json())
        return self._access_token  # type: ignore[return-value]

    def _refresh(self) -> str:
        res = self._client.get(
            f"{self._base_url}/bonum-gateway/ecommerce/auth/refresh",
            headers={"Authorization": f"Bearer {self._refresh_token}"},
        )
        if res.status_code >= 400:
            return self._login()
        self._set_tokens(res.json())
        return self._access_token  # type: ignore[return-value]

    # -- HTTP helpers -------------------------------------------------------

    def _send(
        self,
        method: str,
        path: str,
        body: Any = None,
        card_token: Optional[str] = None,
    ) -> httpx.Response:
        token = self._auth()
        headers: Dict[str, str] = {
            "Authorization": f"Bearer {token}",
            "Accept-Language": self.config.accept_language,
        }
        if card_token:
            headers["X-CARD-TOKEN"] = card_token
        kwargs: Dict[str, Any] = {"headers": headers}
        if body is not None:
            kwargs["json"] = body
        return self._client.request(method, f"{self._base_url}{path}", **kwargs)

    def _request(
        self,
        method: str,
        path: str,
        body: Any = None,
        card_token: Optional[str] = None,
    ) -> Any:
        res = self._send(method, path, body, card_token)
        return _parse_or_raise(res, method, path)

    # -- Web payment / invoices --------------------------------------------

    def get_payment_providers(self) -> List[str]:
        """List the payment providers available for invoices."""
        return self._request(
            "GET", "/bonum-gateway/ecommerce/invoices/payment-providers"
        )

    def create_invoice(self, input_: CreateInvoiceInput) -> InvoiceResponse:
        """Create a web-payment invoice and get the redirect link."""
        wire = self._request(
            "POST", "/bonum-gateway/ecommerce/invoices", _build_invoice_body(input_)
        )
        return InvoiceResponse(
            invoice_id=wire["invoiceId"], follow_up_link=wire["followUpLink"]
        )

    def get_invoice(self, invoice_id: str) -> Any:
        """Get an invoice by ID (test environment helper)."""
        return self._request(
            "GET",
            f"/bonum-gateway/ecommerce/invoices/{quote(invoice_id)}",
        )

    # -- Card tokenization -------------------------------------------------

    def request_card_token(
        self, input_: RequestCardTokenInput
    ) -> RequestCardTokenResponse:
        """Request a card tokenization; redirect the payer to the link."""
        wire = self._request(
            "POST",
            "/mpay-service/merchant/cards/tokenize/request",
            _build_tokenize_body(input_),
        )
        return RequestCardTokenResponse(
            follow_up_link=wire["followUpLink"], id=wire["id"]
        )

    def purchase_with_card_token(self, input_: PurchaseInput) -> PurchaseResponse:
        """Charge a stored card token.

        Does not raise on a declined card (HTTP 400) — inspect
        ``http_status`` (200 = success, 201 = queued, 400 = declined).
        Authentication / server errors still raise :class:`BonumError`.
        """
        res = self._send(
            "POST",
            "/mpay-service/merchant/transaction/purchase",
            {
                "amount": input_.amount,
                "currency": input_.currency,
                "transactionId": input_.transaction_id,
            },
            card_token=input_.card_token,
        )
        return _to_purchase_response(res)

    def rollback_transaction(self, card_token: str, id: str) -> Any:
        """Roll back (refund) a completed purchase by its transaction ID."""
        return self._request(
            "GET",
            f"/mpay-service/merchant/transaction/rollback/{quote(id)}",
            card_token=card_token,
        )

    # -- Subscriptions -----------------------------------------------------

    def list_payment_plans(self) -> List[PaymentPlan]:
        """List the merchant's active payment plans."""
        wire = self._request("GET", "/mpay-service/merchant/values/payment-plans")
        return [_map_payment_plan(p) for p in wire.get("data", [])]

    def subscribe(self, input_: SubscribeInput) -> Any:
        """Subscribe a stored card token to a payment plan."""
        return self._request(
            "POST",
            "/mpay-service/merchant/subscriptions/subscribe",
            _build_subscribe_body(input_),
            card_token=input_.card_token,
        )

    def list_subscriptions(self, card_token: str) -> Any:
        """List the subscriptions attached to a card token."""
        return self._request(
            "GET", "/mpay-service/merchant/subscriptions", card_token=card_token
        )

    def change_subscription_token(
        self, subscription_id: Any, card_token: str
    ) -> Any:
        """Change a subscription to a different (existing) card token."""
        return self._request(
            "PUT",
            f"/mpay-service/merchant/subscriptions/{quote(str(subscription_id))}/change",
            card_token=card_token,
        )

    def change_subscription_with_new_token(self, subscription_id: Any) -> Any:
        """Start linking a brand-new card token to a subscription."""
        return self._request(
            "PUT",
            f"/mpay-service/merchant/subscriptions/{quote(str(subscription_id))}/change/create-new-token",
        )

    def cancel_subscription(self, subscription_id: Any) -> Any:
        """Cancel a subscription (stays active until the next cycle)."""
        return self._request(
            "DELETE",
            f"/mpay-service/merchant/subscriptions/{quote(str(subscription_id))}",
        )

    def delete_subscription(self, subscription_id: Any) -> Any:
        """Permanently delete a subscription (no further charges)."""
        return self._request(
            "DELETE",
            f"/mpay-service/merchant/subscriptions/{quote(str(subscription_id))}/delete",
        )

    # -- QR / deeplink -----------------------------------------------------

    def create_qr(self, input_: CreateQrInput) -> QrResponse:
        """Create a QPay QR payment with bank deeplinks."""
        body: Dict[str, Any] = {
            "amount": input_.amount,
            "transactionId": input_.transaction_id,
        }
        if input_.expires_in is not None:
            body["expiresIn"] = input_.expires_in
        wire = self._request(
            "POST", "/mpay-service/merchant/transaction/qr/create", body
        )
        return _map_qr_response(wire)

    def pay_qr(self, input_: PayQrInput) -> Any:
        """Pay a scanned QPay QR using a stored card token."""
        return self._request(
            "PUT",
            "/merchant/transaction/qr/pay",
            {"qrCode": input_.qr_code, "transactionId": input_.transaction_id},
            card_token=input_.card_token,
        )

    # -- Lifecycle ---------------------------------------------------------

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> "BonumGatewayClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Async client
# ---------------------------------------------------------------------------


class AsyncBonumGatewayClient(_TokenStore):
    """Asynchronous Bonum Gateway Merchant API client.

    Mirrors :class:`BonumGatewayClient` with ``async`` methods.
    """

    def __init__(self, config: BonumGatewayConfig) -> None:
        super().__init__()
        if not config.base_url:
            raise ValueError("AsyncBonumGatewayClient: base_url is required")
        if not config.app_secret:
            raise ValueError("AsyncBonumGatewayClient: app_secret is required")
        if not config.terminal_id:
            raise ValueError("AsyncBonumGatewayClient: terminal_id is required")
        self.config = config
        self._base_url = re.sub(r"/+$", "", config.base_url)
        self._client = httpx.AsyncClient()

    # -- Auth ---------------------------------------------------------------

    async def _auth(self) -> str:
        if self._token_valid():
            return self._access_token  # type: ignore[return-value]
        if self._refresh_valid():
            return await self._refresh()
        return await self._login()

    async def _login(self) -> str:
        res = await self._client.get(
            f"{self._base_url}/bonum-gateway/ecommerce/auth/create",
            headers={
                "Authorization": f"AppSecret {self.config.app_secret}",
                "X-TERMINAL-ID": self.config.terminal_id,
            },
        )
        if res.status_code >= 400:
            raise BonumError(
                f"Bonum Gateway auth failed ({res.status_code})",
                status_code=res.status_code,
                response=res.text,
            )
        self._set_tokens(res.json())
        return self._access_token  # type: ignore[return-value]

    async def _refresh(self) -> str:
        res = await self._client.get(
            f"{self._base_url}/bonum-gateway/ecommerce/auth/refresh",
            headers={"Authorization": f"Bearer {self._refresh_token}"},
        )
        if res.status_code >= 400:
            return await self._login()
        self._set_tokens(res.json())
        return self._access_token  # type: ignore[return-value]

    # -- HTTP helpers -------------------------------------------------------

    async def _send(
        self,
        method: str,
        path: str,
        body: Any = None,
        card_token: Optional[str] = None,
    ) -> httpx.Response:
        token = await self._auth()
        headers: Dict[str, str] = {
            "Authorization": f"Bearer {token}",
            "Accept-Language": self.config.accept_language,
        }
        if card_token:
            headers["X-CARD-TOKEN"] = card_token
        kwargs: Dict[str, Any] = {"headers": headers}
        if body is not None:
            kwargs["json"] = body
        return await self._client.request(method, f"{self._base_url}{path}", **kwargs)

    async def _request(
        self,
        method: str,
        path: str,
        body: Any = None,
        card_token: Optional[str] = None,
    ) -> Any:
        res = await self._send(method, path, body, card_token)
        return _parse_or_raise(res, method, path)

    # -- Web payment / invoices --------------------------------------------

    async def get_payment_providers(self) -> List[str]:
        """List the payment providers available for invoices."""
        return await self._request(
            "GET", "/bonum-gateway/ecommerce/invoices/payment-providers"
        )

    async def create_invoice(self, input_: CreateInvoiceInput) -> InvoiceResponse:
        """Create a web-payment invoice and get the redirect link."""
        wire = await self._request(
            "POST", "/bonum-gateway/ecommerce/invoices", _build_invoice_body(input_)
        )
        return InvoiceResponse(
            invoice_id=wire["invoiceId"], follow_up_link=wire["followUpLink"]
        )

    async def get_invoice(self, invoice_id: str) -> Any:
        """Get an invoice by ID (test environment helper)."""
        return await self._request(
            "GET", f"/bonum-gateway/ecommerce/invoices/{quote(invoice_id)}"
        )

    # -- Card tokenization -------------------------------------------------

    async def request_card_token(
        self, input_: RequestCardTokenInput
    ) -> RequestCardTokenResponse:
        """Request a card tokenization; redirect the payer to the link."""
        wire = await self._request(
            "POST",
            "/mpay-service/merchant/cards/tokenize/request",
            _build_tokenize_body(input_),
        )
        return RequestCardTokenResponse(
            follow_up_link=wire["followUpLink"], id=wire["id"]
        )

    async def purchase_with_card_token(
        self, input_: PurchaseInput
    ) -> PurchaseResponse:
        """Charge a stored card token (does not raise on a 400 decline)."""
        res = await self._send(
            "POST",
            "/mpay-service/merchant/transaction/purchase",
            {
                "amount": input_.amount,
                "currency": input_.currency,
                "transactionId": input_.transaction_id,
            },
            card_token=input_.card_token,
        )
        return _to_purchase_response(res)

    async def rollback_transaction(self, card_token: str, id: str) -> Any:
        """Roll back (refund) a completed purchase by its transaction ID."""
        return await self._request(
            "GET",
            f"/mpay-service/merchant/transaction/rollback/{quote(id)}",
            card_token=card_token,
        )

    # -- Subscriptions -----------------------------------------------------

    async def list_payment_plans(self) -> List[PaymentPlan]:
        """List the merchant's active payment plans."""
        wire = await self._request(
            "GET", "/mpay-service/merchant/values/payment-plans"
        )
        return [_map_payment_plan(p) for p in wire.get("data", [])]

    async def subscribe(self, input_: SubscribeInput) -> Any:
        """Subscribe a stored card token to a payment plan."""
        return await self._request(
            "POST",
            "/mpay-service/merchant/subscriptions/subscribe",
            _build_subscribe_body(input_),
            card_token=input_.card_token,
        )

    async def list_subscriptions(self, card_token: str) -> Any:
        """List the subscriptions attached to a card token."""
        return await self._request(
            "GET", "/mpay-service/merchant/subscriptions", card_token=card_token
        )

    async def change_subscription_token(
        self, subscription_id: Any, card_token: str
    ) -> Any:
        """Change a subscription to a different (existing) card token."""
        return await self._request(
            "PUT",
            f"/mpay-service/merchant/subscriptions/{quote(str(subscription_id))}/change",
            card_token=card_token,
        )

    async def change_subscription_with_new_token(self, subscription_id: Any) -> Any:
        """Start linking a brand-new card token to a subscription."""
        return await self._request(
            "PUT",
            f"/mpay-service/merchant/subscriptions/{quote(str(subscription_id))}/change/create-new-token",
        )

    async def cancel_subscription(self, subscription_id: Any) -> Any:
        """Cancel a subscription (stays active until the next cycle)."""
        return await self._request(
            "DELETE",
            f"/mpay-service/merchant/subscriptions/{quote(str(subscription_id))}",
        )

    async def delete_subscription(self, subscription_id: Any) -> Any:
        """Permanently delete a subscription (no further charges)."""
        return await self._request(
            "DELETE",
            f"/mpay-service/merchant/subscriptions/{quote(str(subscription_id))}/delete",
        )

    # -- QR / deeplink -----------------------------------------------------

    async def create_qr(self, input_: CreateQrInput) -> QrResponse:
        """Create a QPay QR payment with bank deeplinks."""
        body: Dict[str, Any] = {
            "amount": input_.amount,
            "transactionId": input_.transaction_id,
        }
        if input_.expires_in is not None:
            body["expiresIn"] = input_.expires_in
        wire = await self._request(
            "POST", "/mpay-service/merchant/transaction/qr/create", body
        )
        return _map_qr_response(wire)

    async def pay_qr(self, input_: PayQrInput) -> Any:
        """Pay a scanned QPay QR using a stored card token."""
        return await self._request(
            "PUT",
            "/merchant/transaction/qr/pay",
            {"qrCode": input_.qr_code, "transactionId": input_.transaction_id},
            card_token=input_.card_token,
        )

    # -- Lifecycle ---------------------------------------------------------

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    async def __aenter__(self) -> "AsyncBonumGatewayClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()


# ---------------------------------------------------------------------------
# Shared response handling
# ---------------------------------------------------------------------------


def _parse_body(res: httpx.Response) -> Any:
    if res.status_code == 204:
        return None
    content_type = res.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            return res.json()
        except ValueError:
            return res.text
    return res.text


def _parse_or_raise(res: httpx.Response, method: str, path: str) -> Any:
    body = _parse_body(res)
    if res.status_code >= 400:
        raise BonumError(
            f"Bonum Gateway error: {method} {path} ({res.status_code})",
            status_code=res.status_code,
            response=body,
        )
    return body


def _to_purchase_response(res: httpx.Response) -> PurchaseResponse:
    body = _parse_body(res)
    # 401 / 5xx are genuine errors; 200/201/400 are business outcomes.
    if res.status_code == 401 or res.status_code >= 500:
        raise BonumError(
            "Bonum Gateway error: POST "
            f"/mpay-service/merchant/transaction/purchase ({res.status_code})",
            status_code=res.status_code,
            response=body,
        )
    error_code = body.get("errorCode") if isinstance(body, dict) else None
    return PurchaseResponse(
        http_status=res.status_code,
        error_code=error_code if isinstance(error_code, str) else None,
        raw=body,
    )
