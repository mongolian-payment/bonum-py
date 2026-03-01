"""Tests for the Bonum PSP payment SDK."""

import os
from typing import Any, Dict
from unittest.mock import patch

import httpx
import pytest
import pytest_asyncio

from mongolian_payment_bonum import (
    AsyncBonumClient,
    BonumClient,
    BonumConfig,
    BonumError,
    MerchantValidateInput,
    PaymentProcessResponse,
    ProcessGooglePayInput,
    ProcessPaymentInput,
    load_config_from_env,
)

# ── Fixtures ──


@pytest.fixture
def config() -> BonumConfig:
    return BonumConfig(
        endpoint="https://psp.bonum.test/",
        merchant_key="test-merchant-key",
    )


@pytest.fixture
def payment_input() -> ProcessPaymentInput:
    return ProcessPaymentInput(
        token="payment-token-123",
        order_id="ORDER-001",
    )


@pytest.fixture
def google_pay_input() -> ProcessGooglePayInput:
    return ProcessGooglePayInput(
        token="gpay-token-456",
        order_id="ORDER-002",
        amount=50000,
        currency_code="MNT",
    )


def _make_json_response(
    status_code: int,
    json_data: Dict[str, Any],
    method: str = "POST",
    url: str = "https://psp.bonum.test/api/payment/process",
) -> httpx.Response:
    return httpx.Response(
        status_code=status_code,
        json=json_data,
        request=httpx.Request(method, url),
    )


# ============================================================================
# Sync Client Tests
# ============================================================================


class TestBonumClient:
    """Tests for the synchronous BonumClient."""

    def test_constructor_strips_trailing_slash(self, config: BonumConfig) -> None:
        client = BonumClient(config)
        assert client._endpoint == "https://psp.bonum.test"

    def test_constructor_strips_multiple_trailing_slashes(self) -> None:
        config = BonumConfig(
            endpoint="https://psp.bonum.test///",
            merchant_key="key",
        )
        client = BonumClient(config)
        assert client._endpoint == "https://psp.bonum.test"

    def test_constructor_requires_endpoint(self) -> None:
        with pytest.raises(ValueError, match="endpoint is required"):
            BonumClient(BonumConfig(endpoint="", merchant_key="key"))

    def test_constructor_requires_merchant_key(self) -> None:
        with pytest.raises(ValueError, match="merchant_key is required"):
            BonumClient(
                BonumConfig(endpoint="https://psp.bonum.test", merchant_key="")
            )

    def test_process_payment(
        self,
        config: BonumConfig,
        payment_input: ProcessPaymentInput,
    ) -> None:
        mock_response = _make_json_response(
            200,
            {
                "success": True,
                "status_code": "000",
                "orderId": "ORDER-001",
                "desc": "Payment successful",
            },
        )

        client = BonumClient(config)

        with patch.object(
            client._client, "request", return_value=mock_response
        ) as mock:
            result = client.process_payment(payment_input)

            mock.assert_called_once()
            call_kwargs = mock.call_args
            body = call_kwargs.kwargs["json"]

            assert body["token"] == "payment-token-123"
            assert body["orderId"] == "ORDER-001"

            headers = call_kwargs.kwargs["headers"]
            assert headers["x-merchant-key"] == "test-merchant-key"
            assert headers["Content-Type"] == "application/json"

        assert result.success is True
        assert result.status_code == "000"
        assert result.order_id == "ORDER-001"
        assert result.desc == "Payment successful"

    def test_process_google_pay(
        self,
        config: BonumConfig,
        google_pay_input: ProcessGooglePayInput,
    ) -> None:
        mock_response = _make_json_response(
            200,
            {
                "success": True,
                "status_code": "000",
                "orderId": "ORDER-002",
                "desc": "Google Pay OK",
            },
            url="https://psp.bonum.test/api/payment/process/google",
        )

        client = BonumClient(config)

        with patch.object(
            client._client, "request", return_value=mock_response
        ) as mock:
            result = client.process_google_pay(google_pay_input)

            mock.assert_called_once()
            body = mock.call_args.kwargs["json"]

            assert body["token"] == "gpay-token-456"
            assert body["order_id"] == "ORDER-002"
            assert body["amount"] == "50000"
            assert body["currency_code"] == "MNT"

        assert result.success is True
        assert result.order_id == "ORDER-002"

    def test_google_pay_amount_converted_to_string(
        self, config: BonumConfig
    ) -> None:
        mock_response = _make_json_response(
            200,
            {"success": True, "status_code": "000", "orderId": "X", "desc": ""},
            url="https://psp.bonum.test/api/payment/process/google",
        )

        client = BonumClient(config)

        with patch.object(
            client._client, "request", return_value=mock_response
        ) as mock:
            client.process_google_pay(
                ProcessGooglePayInput(
                    token="tok",
                    order_id="ORD",
                    amount=1234.56,
                    currency_code="USD",
                )
            )

            body = mock.call_args.kwargs["json"]
            assert body["amount"] == "1234.56"
            assert isinstance(body["amount"], str)

    def test_validate_merchant(self, config: BonumConfig) -> None:
        mock_response = _make_json_response(
            200,
            {"merchantSession": "session-data"},
            url="https://psp.bonum.test/api/merchant/validate",
        )

        client = BonumClient(config)

        with patch.object(
            client._client, "request", return_value=mock_response
        ) as mock:
            result = client.validate_merchant(
                MerchantValidateInput(
                    validation_url="https://apple-pay-gateway.apple.com/paymentservices/startSession"
                )
            )

            body = mock.call_args.kwargs["json"]
            assert body["validationURL"] == (
                "https://apple-pay-gateway.apple.com/paymentservices/startSession"
            )

        assert result == {"merchantSession": "session-data"}

    def test_get_payment_log(self, config: BonumConfig) -> None:
        mock_response = _make_json_response(
            200,
            [
                {
                    "merchant_order_id": "ORDER-001",
                    "amount": 50000,
                    "success": True,
                    "createdAt": "2025-01-15T10:30:00Z",
                },
                {
                    "merchant_order_id": "ORDER-001",
                    "amount": 50000,
                    "success": False,
                    "createdAt": "2025-01-15T10:25:00Z",
                },
            ],
            method="GET",
            url="https://psp.bonum.test/api/payment-log/read?order_id=ORDER-001",
        )

        client = BonumClient(config)

        with patch.object(
            client._client, "request", return_value=mock_response
        ) as mock:
            result = client.get_payment_log("ORDER-001")

            mock.assert_called_once()
            call_args = mock.call_args
            assert call_args.args[0] == "GET"

        assert len(result) == 2
        assert result[0].merchant_order_id == "ORDER-001"
        assert result[0].amount == 50000
        assert result[0].success is True
        assert result[0].created_at == "2025-01-15T10:30:00Z"
        assert result[1].success is False

    def test_get_payment_log_url_encodes_order_id(
        self, config: BonumConfig
    ) -> None:
        mock_response = _make_json_response(
            200,
            [],
            method="GET",
            url="https://psp.bonum.test/api/payment-log/read?order_id=ORDER%20001",
        )

        client = BonumClient(config)

        with patch.object(
            client._client, "request", return_value=mock_response
        ) as mock:
            client.get_payment_log("ORDER 001")

            call_url = mock.call_args.args[1]
            assert "ORDER%20001" in call_url

    def test_http_error_raises_bonum_error(self, config: BonumConfig) -> None:
        mock_response = _make_json_response(
            500,
            {"error": "Internal Server Error"},
        )

        client = BonumClient(config)

        with patch.object(client._client, "request", return_value=mock_response):
            with pytest.raises(BonumError, match="500") as exc_info:
                client.process_payment(
                    ProcessPaymentInput(token="tok", order_id="ORD-ERR")
                )

            assert exc_info.value.status_code == 500
            assert exc_info.value.response == {"error": "Internal Server Error"}

    def test_network_error_raises_bonum_error(self, config: BonumConfig) -> None:
        client = BonumClient(config)

        with patch.object(
            client._client,
            "request",
            side_effect=httpx.ConnectError("Connection refused"),
        ):
            with pytest.raises(BonumError, match="Network error"):
                client.process_payment(
                    ProcessPaymentInput(token="tok", order_id="ORD")
                )

    def test_invalid_json_raises_bonum_error(self, config: BonumConfig) -> None:
        mock_response = httpx.Response(
            status_code=200,
            content=b"not json",
            headers={"content-type": "application/json"},
            request=httpx.Request(
                "POST", "https://psp.bonum.test/api/payment/process"
            ),
        )

        client = BonumClient(config)

        with patch.object(client._client, "request", return_value=mock_response):
            with pytest.raises(BonumError, match="Invalid JSON"):
                client.process_payment(
                    ProcessPaymentInput(token="tok", order_id="ORD-BAD")
                )

    def test_context_manager(self, config: BonumConfig) -> None:
        with BonumClient(config) as client:
            assert client._endpoint == "https://psp.bonum.test"

    def test_missing_fields_default(self, config: BonumConfig) -> None:
        mock_response = _make_json_response(200, {})

        client = BonumClient(config)

        with patch.object(client._client, "request", return_value=mock_response):
            result = client.process_payment(
                ProcessPaymentInput(token="tok", order_id="ORD-EMPTY")
            )

        assert result.success is False
        assert result.status_code == ""
        assert result.order_id == ""
        assert result.desc == ""


# ============================================================================
# Async Client Tests
# ============================================================================


class TestAsyncBonumClient:
    """Tests for the asynchronous AsyncBonumClient."""

    @pytest.mark.asyncio
    async def test_process_payment(
        self,
        config: BonumConfig,
        payment_input: ProcessPaymentInput,
    ) -> None:
        mock_response = _make_json_response(
            200,
            {
                "success": True,
                "status_code": "000",
                "orderId": "ORDER-001",
                "desc": "OK",
            },
        )

        client = AsyncBonumClient(config)

        with patch.object(
            client._client, "request", return_value=mock_response
        ) as mock:
            result = await client.process_payment(payment_input)

            mock.assert_called_once()
            body = mock.call_args.kwargs["json"]
            assert body["token"] == "payment-token-123"
            assert body["orderId"] == "ORDER-001"

        assert result.success is True
        assert result.order_id == "ORDER-001"

        await client.close()

    @pytest.mark.asyncio
    async def test_process_google_pay(
        self,
        config: BonumConfig,
        google_pay_input: ProcessGooglePayInput,
    ) -> None:
        mock_response = _make_json_response(
            200,
            {
                "success": True,
                "status_code": "000",
                "orderId": "ORDER-002",
                "desc": "Google Pay OK",
            },
            url="https://psp.bonum.test/api/payment/process/google",
        )

        client = AsyncBonumClient(config)

        with patch.object(
            client._client, "request", return_value=mock_response
        ) as mock:
            result = await client.process_google_pay(google_pay_input)

            body = mock.call_args.kwargs["json"]
            assert body["amount"] == "50000"
            assert body["currency_code"] == "MNT"

        assert result.success is True

        await client.close()

    @pytest.mark.asyncio
    async def test_get_payment_log(self, config: BonumConfig) -> None:
        mock_response = _make_json_response(
            200,
            [
                {
                    "merchant_order_id": "ORDER-ASYNC",
                    "amount": 25000,
                    "success": True,
                    "createdAt": "2025-06-01T12:00:00Z",
                },
            ],
            method="GET",
            url="https://psp.bonum.test/api/payment-log/read?order_id=ORDER-ASYNC",
        )

        client = AsyncBonumClient(config)

        with patch.object(client._client, "request", return_value=mock_response):
            result = await client.get_payment_log("ORDER-ASYNC")

        assert len(result) == 1
        assert result[0].merchant_order_id == "ORDER-ASYNC"
        assert result[0].amount == 25000

        await client.close()

    @pytest.mark.asyncio
    async def test_validate_merchant(self, config: BonumConfig) -> None:
        mock_response = _make_json_response(
            200,
            {"session": "data"},
            url="https://psp.bonum.test/api/merchant/validate",
        )

        client = AsyncBonumClient(config)

        with patch.object(client._client, "request", return_value=mock_response):
            result = await client.validate_merchant(
                MerchantValidateInput(validation_url="https://apple.com/validate")
            )

        assert result == {"session": "data"}

        await client.close()

    @pytest.mark.asyncio
    async def test_http_error_raises_bonum_error(
        self, config: BonumConfig
    ) -> None:
        mock_response = _make_json_response(
            403,
            {"error": "Forbidden"},
        )

        client = AsyncBonumClient(config)

        with patch.object(client._client, "request", return_value=mock_response):
            with pytest.raises(BonumError, match="403"):
                await client.process_payment(
                    ProcessPaymentInput(token="tok", order_id="ORD-FORBID")
                )

        await client.close()

    @pytest.mark.asyncio
    async def test_network_error_raises_bonum_error(
        self, config: BonumConfig
    ) -> None:
        client = AsyncBonumClient(config)

        with patch.object(
            client._client,
            "request",
            side_effect=httpx.ConnectError("Connection refused"),
        ):
            with pytest.raises(BonumError, match="Network error"):
                await client.process_payment(
                    ProcessPaymentInput(token="tok", order_id="ORD")
                )

        await client.close()

    @pytest.mark.asyncio
    async def test_async_context_manager(self, config: BonumConfig) -> None:
        async with AsyncBonumClient(config) as client:
            assert client._endpoint == "https://psp.bonum.test"


# ============================================================================
# Config Tests
# ============================================================================


class TestLoadConfigFromEnv:
    """Tests for load_config_from_env."""

    def test_loads_all_env_vars(self) -> None:
        env = {
            "BONUM_ENDPOINT": "https://psp.bonum.test",
            "BONUM_MERCHANT_KEY": "my-merchant-key",
        }
        with patch.dict(os.environ, env, clear=False):
            cfg = load_config_from_env()

        assert cfg.endpoint == "https://psp.bonum.test"
        assert cfg.merchant_key == "my-merchant-key"

    def test_missing_endpoint_raises(self) -> None:
        env = {
            "BONUM_MERCHANT_KEY": "key",
        }
        with patch.dict(os.environ, env, clear=False):
            os.environ.pop("BONUM_ENDPOINT", None)
            with pytest.raises(ValueError, match="BONUM_ENDPOINT"):
                load_config_from_env()

    def test_missing_merchant_key_raises(self) -> None:
        env = {
            "BONUM_ENDPOINT": "https://psp.bonum.test",
        }
        with patch.dict(os.environ, env, clear=False):
            os.environ.pop("BONUM_MERCHANT_KEY", None)
            with pytest.raises(ValueError, match="BONUM_MERCHANT_KEY"):
                load_config_from_env()


# ============================================================================
# Error Tests
# ============================================================================


class TestBonumError:
    """Tests for BonumError."""

    def test_basic_error(self) -> None:
        err = BonumError("something went wrong")
        assert str(err) == "something went wrong"
        assert err.status_code is None
        assert err.response is None

    def test_error_with_status_code(self) -> None:
        err = BonumError("bad request", status_code=400)
        assert err.status_code == 400

    def test_error_with_response(self) -> None:
        body = {"error": "details"}
        err = BonumError("api error", status_code=500, response=body)
        assert err.status_code == 500
        assert err.response == body

    def test_is_exception(self) -> None:
        err = BonumError("test")
        assert isinstance(err, Exception)
