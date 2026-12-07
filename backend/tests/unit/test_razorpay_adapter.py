"""
Phase 11 Razorpay adapter unit tests. No live Razorpay account or
network access -- the HTTP layer is a fake object with the same
`.post(url, json=, auth=, timeout=)` contract as httpx.Client, and
webhook signature verification is exercised directly (it's pure HMAC,
no network involved at all).
"""
from decimal import Decimal

import httpx
import pytest

from app.modules.razorpay.adapter import (
    RazorpayAdapter,
    RazorpayAuthenticationError,
    RazorpayInvalidRequestError,
    RazorpayNotConfiguredError,
    RazorpayProviderError,
    RazorpayTimeoutError,
    verify_webhook_signature,
)


class _FakeResponse:
    def __init__(self, status_code: int, json_body: dict):
        self.status_code = status_code
        self._json_body = json_body

    def json(self):
        return self._json_body


class _FakeHttpClient:
    def __init__(self, response=None, exception=None):
        self._response = response
        self._exception = exception
        self.calls = []

    def post(self, url, json=None, auth=None, timeout=None):
        self.calls.append({"url": url, "json": json, "auth": auth, "timeout": timeout})
        if self._exception is not None:
            raise self._exception
        return self._response


def _adapter(http_client) -> RazorpayAdapter:
    return RazorpayAdapter(key_id="rzp_test_key", key_secret="rzp_test_secret", http_client=http_client)


# ---------------- create_payment_link ----------------

def test_create_payment_link_success():
    fake = _FakeHttpClient(response=_FakeResponse(200, {
        "id": "plink_abc123", "short_url": "https://rzp.io/i/abc123", "status": "created",
        "amount": 52500, "currency": "INR",
    }))
    result = _adapter(fake).create_payment_link(
        amount=Decimal("525.00"), currency="INR", description="Recovery for order X", reference_id="ref-1",
    )
    assert result.provider_reference_id == "plink_abc123"
    assert result.short_url == "https://rzp.io/i/abc123"
    assert result.status == "created"
    assert result.amount == Decimal("525.00")
    assert result.currency == "INR"

    # Amount sent to Razorpay is integer paise, never a float/decimal.
    sent_body = fake.calls[0]["json"]
    assert sent_body["amount"] == 52500
    assert isinstance(sent_body["amount"], int)
    assert sent_body["reference_id"] == "ref-1"
    assert sent_body["notes"]["revenuepilot_reference_id"] == "ref-1"
    # Credentials are sent via HTTP Basic Auth, never in the JSON body.
    assert fake.calls[0]["auth"] == ("rzp_test_key", "rzp_test_secret")
    assert "rzp_test_secret" not in str(sent_body)


def test_create_payment_link_not_configured_without_credentials():
    adapter = RazorpayAdapter(key_id="", key_secret="", http_client=_FakeHttpClient())
    with pytest.raises(RazorpayNotConfiguredError):
        adapter.create_payment_link(amount=Decimal("100"), currency="INR", description="x", reference_id="r")


def test_create_payment_link_authentication_error():
    fake = _FakeHttpClient(response=_FakeResponse(401, {"error": {"description": "Invalid key"}}))
    with pytest.raises(RazorpayAuthenticationError):
        _adapter(fake).create_payment_link(amount=Decimal("100"), currency="INR", description="x", reference_id="r")


def test_create_payment_link_invalid_request_error():
    fake = _FakeHttpClient(response=_FakeResponse(400, {"error": {"description": "amount must be positive"}}))
    with pytest.raises(RazorpayInvalidRequestError, match="amount must be positive"):
        _adapter(fake).create_payment_link(amount=Decimal("100"), currency="INR", description="x", reference_id="r")


def test_create_payment_link_server_error():
    fake = _FakeHttpClient(response=_FakeResponse(500, {}))
    with pytest.raises(RazorpayProviderError):
        _adapter(fake).create_payment_link(amount=Decimal("100"), currency="INR", description="x", reference_id="r")


def test_create_payment_link_timeout():
    fake = _FakeHttpClient(exception=httpx.TimeoutException("timed out"))
    with pytest.raises(RazorpayTimeoutError):
        _adapter(fake).create_payment_link(amount=Decimal("100"), currency="INR", description="x", reference_id="r")


def test_create_payment_link_network_error():
    fake = _FakeHttpClient(exception=httpx.ConnectError("connection refused"))
    with pytest.raises(RazorpayProviderError):
        _adapter(fake).create_payment_link(amount=Decimal("100"), currency="INR", description="x", reference_id="r")


def test_create_payment_link_malformed_response():
    fake = _FakeHttpClient(response=_FakeResponse(200, {"unexpected": "shape"}))
    with pytest.raises(RazorpayProviderError):
        _adapter(fake).create_payment_link(amount=Decimal("100"), currency="INR", description="x", reference_id="r")


def test_is_configured():
    assert _adapter(_FakeHttpClient()).is_configured() is True
    assert RazorpayAdapter(key_id="", key_secret="", http_client=_FakeHttpClient()).is_configured() is False
    assert RazorpayAdapter(key_id="k", key_secret="", http_client=_FakeHttpClient()).is_configured() is False


# ---------------- verify_webhook_signature ----------------

def test_verify_webhook_signature_valid():
    import hashlib
    import hmac

    secret = "whsec_test"
    body = b'{"event":"payment.captured"}'
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, signature, secret) is True


def test_verify_webhook_signature_invalid():
    assert verify_webhook_signature(b'{"event":"x"}', "0" * 64, "whsec_test") is False


def test_verify_webhook_signature_missing_signature():
    assert verify_webhook_signature(b'{"event":"x"}', None, "whsec_test") is False
    assert verify_webhook_signature(b'{"event":"x"}', "", "whsec_test") is False


def test_verify_webhook_signature_missing_secret():
    assert verify_webhook_signature(b'{"event":"x"}', "somesignature", "") is False


def test_verify_webhook_signature_tampered_body():
    import hashlib
    import hmac

    secret = "whsec_test"
    original_body = b'{"event":"payment.captured","amount":100}'
    signature = hmac.new(secret.encode(), original_body, hashlib.sha256).hexdigest()
    tampered_body = b'{"event":"payment.captured","amount":999999}'
    assert verify_webhook_signature(tampered_body, signature, secret) is False
