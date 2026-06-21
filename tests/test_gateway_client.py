"""Tests for BonumGatewayClient and AsyncBonumGatewayClient."""

import json

import httpx
import pytest

from mongolian_payment_bonum import (
    AsyncBonumGatewayClient,
    BonumError,
    BonumGatewayClient,
    BonumGatewayConfig,
    CreateInvoiceInput,
    CreateQrInput,
    PurchaseInput,
    compute_webhook_checksum,
    parse_webhook_event,
    verify_webhook_checksum,
)

CONFIG = BonumGatewayConfig(
    base_url="https://testapi.bonum.mn",
    app_secret="test-app-secret",
    terminal_id="10000001",
    checksum_key="secret-key",
)

AUTH_RESPONSE = {
    "tokenType": "Bearer",
    "accessToken": "access-1",
    "expiresIn": 1800,
    "refreshToken": "refresh-1",
    "refreshExpiresIn": 2000,
    "unit": "SECONDS",
}


class Router:
    """Records requests and routes MockTransport responses by URL fragment."""

    def __init__(self, routes):
        self.routes = routes
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        for fragment, builder in self.routes.items():
            if fragment in str(request.url):
                return builder(request)
        raise AssertionError(f"Unexpected request to {request.url}")

    def count(self, fragment: str) -> int:
        return sum(1 for r in self.requests if fragment in str(r.url))

    def find(self, fragment: str) -> httpx.Request:
        for r in self.requests:
            if fragment in str(r.url):
                return r
        raise AssertionError(f"No request to {fragment}")


def _sync_client(router: Router) -> BonumGatewayClient:
    client = BonumGatewayClient(CONFIG)
    client._client = httpx.Client(transport=httpx.MockTransport(router))
    return client


def _async_client(router: Router) -> AsyncBonumGatewayClient:
    client = AsyncBonumGatewayClient(CONFIG)
    client._client = httpx.AsyncClient(transport=httpx.MockTransport(router))
    return client


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


def test_login_headers_and_token_caching():
    router = Router(
        {
            "/auth/create": lambda r: httpx.Response(200, json=AUTH_RESPONSE),
            "/payment-providers": lambda r: httpx.Response(
                200, json=["QPAY", "E_COMMERCE"]
            ),
        }
    )
    client = _sync_client(router)
    client.get_payment_providers()
    client.get_payment_providers()

    assert router.count("/auth/create") == 1  # token cached
    auth_req = router.find("/auth/create")
    assert auth_req.headers["authorization"] == "AppSecret test-app-secret"
    assert auth_req.headers["x-terminal-id"] == "10000001"


def test_auth_429_raises():
    router = Router(
        {"/auth/create": lambda r: httpx.Response(429, json={"status": 429})}
    )
    client = _sync_client(router)
    with pytest.raises(BonumError):
        client.get_payment_providers()


# ---------------------------------------------------------------------------
# Invoices
# ---------------------------------------------------------------------------


def test_create_invoice():
    router = Router(
        {
            "/auth/create": lambda r: httpx.Response(200, json=AUTH_RESPONSE),
            "/ecommerce/invoices": lambda r: httpx.Response(
                200,
                json={"invoiceId": "inv-1", "followUpLink": "https://e/inv-1"},
            ),
        }
    )
    client = _sync_client(router)
    res = client.create_invoice(
        CreateInvoiceInput(
            amount=1000,
            callback="https://example.com/webhook",
            transaction_id="ORDER-1",
            providers=["QPAY"],
        )
    )
    assert res.invoice_id == "inv-1"
    assert res.follow_up_link == "https://e/inv-1"

    req = router.find("/ecommerce/invoices")
    body = json.loads(req.content)
    assert body == {
        "amount": 1000,
        "callback": "https://example.com/webhook",
        "transactionId": "ORDER-1",
        "providers": ["QPAY"],
    }


# ---------------------------------------------------------------------------
# Card tokenization
# ---------------------------------------------------------------------------


def test_purchase_sends_card_token_and_no_raise_on_400():
    router = Router(
        {
            "/auth/create": lambda r: httpx.Response(200, json=AUTH_RESPONSE),
            "/transaction/purchase": lambda r: httpx.Response(
                400, json={"errorCode": "FAILED"}
            ),
        }
    )
    client = _sync_client(router)
    res = client.purchase_with_card_token(
        PurchaseInput(card_token="card-1", amount=15000, transaction_id="t1")
    )
    assert res.http_status == 400
    assert res.error_code == "FAILED"

    req = router.find("/transaction/purchase")
    assert req.headers["x-card-token"] == "card-1"
    assert json.loads(req.content) == {
        "amount": 15000,
        "currency": "MNT",
        "transactionId": "t1",
    }


def test_purchase_raises_on_401():
    router = Router(
        {
            "/auth/create": lambda r: httpx.Response(200, json=AUTH_RESPONSE),
            "/transaction/purchase": lambda r: httpx.Response(401, json={}),
        }
    )
    client = _sync_client(router)
    with pytest.raises(BonumError):
        client.purchase_with_card_token(
            PurchaseInput(card_token="c", amount=1, transaction_id="t")
        )


# ---------------------------------------------------------------------------
# Subscriptions / QR
# ---------------------------------------------------------------------------


def test_list_payment_plans():
    router = Router(
        {
            "/auth/create": lambda r: httpx.Response(200, json=AUTH_RESPONSE),
            "/payment-plans": lambda r: httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "planId": 1,
                            "name": "Weekly",
                            "recurringType": "WEEKLY",
                            "amount": 5000,
                            "status": "ACTIVE",
                            "retryCount": 3,
                        }
                    ],
                    "status": 200,
                },
            ),
        }
    )
    client = _sync_client(router)
    plans = client.list_payment_plans()
    assert len(plans) == 1
    assert plans[0].plan_id == 1
    assert plans[0].recurring_type == "WEEKLY"


def test_create_qr_unwraps_data():
    router = Router(
        {
            "/auth/create": lambda r: httpx.Response(200, json=AUTH_RESPONSE),
            "/transaction/qr/create": lambda r: httpx.Response(
                200,
                json={
                    "data": {
                        "invoiceId": "qr-1",
                        "qrCode": "0002...",
                        "qrImage": "base64",
                        "links": [{"name": "Khan bank", "link": "khanbank://q"}],
                    }
                },
            ),
        }
    )
    client = _sync_client(router)
    qr = client.create_qr(CreateQrInput(amount=10000, transaction_id="t1"))
    assert qr.invoice_id == "qr-1"
    assert qr.links[0].name == "Khan bank"


# ---------------------------------------------------------------------------
# Async smoke test
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_async_create_invoice():
    router = Router(
        {
            "/auth/create": lambda r: httpx.Response(200, json=AUTH_RESPONSE),
            "/ecommerce/invoices": lambda r: httpx.Response(
                200, json={"invoiceId": "inv-async", "followUpLink": "https://e/a"}
            ),
        }
    )
    client = _async_client(router)
    res = await client.create_invoice(
        CreateInvoiceInput(
            amount=1, callback="https://e/cb", transaction_id="A1"
        )
    )
    assert res.invoice_id == "inv-async"
    await client.close()


# ---------------------------------------------------------------------------
# Webhook checksum
# ---------------------------------------------------------------------------


def test_webhook_checksum_roundtrip():
    raw = '{"a":1}'
    key = "secret-key"
    digest = compute_webhook_checksum(raw, key)
    assert len(digest) == 64
    assert verify_webhook_checksum(raw, digest, key) is True
    assert verify_webhook_checksum(raw, "deadbeef", key) is False
    assert verify_webhook_checksum(raw, None, key) is False
    assert verify_webhook_checksum('{"a":2}', digest, key) is False


def test_parse_webhook_event():
    event = parse_webhook_event(
        '{"type":"PAYMENT","status":"SUCCESS","message":"","body":{"transactionId":"N1"}}'
    )
    assert event.type == "PAYMENT"
    assert event.status == "SUCCESS"
    assert event.body["transactionId"] == "N1"
