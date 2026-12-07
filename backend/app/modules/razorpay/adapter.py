"""
Razorpay Test Mode adapter -- the ONLY module that talks to Razorpay's
API or handles a Razorpay credential directly. Everything else
(execution engine, webhook router/service) depends on this thin
interface, never on Razorpay-specific request/response shapes.

IMPLEMENTATION NOTE: this uses `httpx` (already a project dependency,
used elsewhere for the test client) to call Razorpay's REST API
directly with HTTP Basic Auth, rather than the `razorpay` PyPI package
pinned in `requirements.txt` from an earlier phase. That package
imports `pkg_resources` (part of `setuptools`) at import time, which is
no longer bundled by default in Python 3.12 virtualenvs -- so the
pinned `razorpay==1.4.2` cannot actually be imported in this
environment without adding `setuptools` as a new dependency solely to
unblock an SDK used for exactly two thin operations. Reimplementing
those two operations directly is a few lines: HMAC-SHA256 webhook
verification (stdlib `hmac`/`hashlib`) and one POST request to create a
Payment Link (`httpx`, already present). See README "Razorpay Test
Mode" section for this decision.
"""
import hashlib
import hmac
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

from app.core.config import get_settings

DEFAULT_API_BASE_URL = "https://api.razorpay.com/v1"


class RazorpayError(Exception):
    """Base class for any Razorpay adapter failure."""


class RazorpayNotConfiguredError(RazorpayError):
    """RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are not configured."""


class RazorpayAuthenticationError(RazorpayError):
    """Razorpay rejected the configured credentials (401/403)."""


class RazorpayInvalidRequestError(RazorpayError):
    """Razorpay rejected the request as malformed (400/422)."""


class RazorpayTimeoutError(RazorpayError):
    """The request to Razorpay timed out."""


class RazorpayProviderError(RazorpayError):
    """Razorpay returned an unexpected/server error, or an unparsable response."""


@dataclass(frozen=True)
class PaymentLinkResult:
    """The subset of a Razorpay Payment Link response RevenuePilot actually needs."""

    provider_reference_id: str  # Razorpay's payment link id, e.g. "plink_..."
    short_url: str
    status: str
    amount: Decimal
    currency: str


def _error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
        description = data.get("error", {}).get("description")
        return str(description) if description else "Razorpay rejected the request."
    except ValueError:
        return "Razorpay rejected the request."


class RazorpayAdapter:
    """
    Thin, mockable wrapper around the Razorpay REST API. Tests inject a
    fake `http_client` (anything exposing `.post(url, json=..., auth=...,
    timeout=...)` with the same return/exception contract as
    `httpx.Client`) rather than making real network calls.
    """

    def __init__(
        self,
        key_id: str,
        key_secret: str,
        api_base_url: str = DEFAULT_API_BASE_URL,
        timeout_seconds: float = 15.0,
        http_client: httpx.Client | None = None,
    ):
        self._key_id = key_id
        self._key_secret = key_secret
        self._api_base_url = (api_base_url or DEFAULT_API_BASE_URL).rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._http_client = http_client

    def is_configured(self) -> bool:
        return bool(self._key_id) and bool(self._key_secret)

    def create_payment_link(
        self,
        *,
        amount: Decimal,
        currency: str,
        description: str,
        reference_id: str,
        customer_name: str | None = None,
        customer_email: str | None = None,
        customer_contact: str | None = None,
    ) -> PaymentLinkResult:
        """
        Creates a Razorpay Test Mode Payment Link. `reference_id` is
        RevenuePilot's own internal Payment row id (a UUID string) --
        it is echoed back by Razorpay on the resulting payment/order
        entities and in `notes`, which is how the webhook handler later
        matches an incoming `payment.captured`/`order.paid` event back
        to the RevenuePilot record that initiated it (see
        app/modules/razorpay/events.py), without ever trusting a
        client-supplied identifier.
        """
        if not self.is_configured():
            raise RazorpayNotConfiguredError(
                "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET are not configured. Add Razorpay Test Mode "
                "credentials to your environment to enable real Payment Link creation."
            )

        body: dict[str, Any] = {
            # Razorpay amounts are always integer paise, never a decimal/float.
            "amount": int((amount * 100).to_integral_value()),
            "currency": currency,
            "description": description[:2048],
            "reference_id": reference_id,
            "notes": {"revenuepilot_reference_id": reference_id},
        }
        customer: dict[str, str] = {}
        if customer_name:
            customer["name"] = customer_name
        if customer_email:
            customer["email"] = customer_email
        if customer_contact:
            customer["contact"] = customer_contact
        if customer:
            body["customer"] = customer
            body["notify"] = {"sms": bool(customer_contact), "email": bool(customer_email)}

        client = self._http_client or httpx
        try:
            response = client.post(
                f"{self._api_base_url}/payment_links",
                json=body,
                auth=(self._key_id, self._key_secret),
                timeout=self._timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise RazorpayTimeoutError("Timed out contacting Razorpay.") from exc
        except httpx.HTTPError as exc:
            raise RazorpayProviderError(f"Could not reach Razorpay ({type(exc).__name__}).") from exc

        if response.status_code in (401, 403):
            raise RazorpayAuthenticationError("Razorpay rejected the configured credentials.")
        if response.status_code in (400, 422):
            raise RazorpayInvalidRequestError(_error_message(response))
        if response.status_code >= 500:
            raise RazorpayProviderError("Razorpay returned a server error.")
        if response.status_code not in (200, 201):
            raise RazorpayProviderError(f"Unexpected Razorpay response status {response.status_code}.")

        try:
            data = response.json()
            return PaymentLinkResult(
                provider_reference_id=data["id"],
                short_url=data["short_url"],
                status=data["status"],
                amount=Decimal(data["amount"]) / Decimal(100),
                currency=data["currency"],
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise RazorpayProviderError("Received a malformed response from Razorpay.") from exc


def verify_webhook_signature(payload_body: bytes, signature: str | None, webhook_secret: str) -> bool:
    """
    HMAC-SHA256 hex-digest verification, exactly as Razorpay's webhook
    documentation specifies: the signature is HMAC-SHA256 of the raw
    request body, keyed by the webhook secret, hex-encoded. Uses
    `hmac.compare_digest` for a constant-time comparison to avoid a
    timing side-channel. Never raises -- returns False for any
    missing/empty input, and callers always treat False as "reject".
    """
    if not signature or not webhook_secret:
        return False
    expected = hmac.new(webhook_secret.encode("utf-8"), payload_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def build_razorpay_adapter() -> RazorpayAdapter:
    """FastAPI-dependency-friendly factory -- reads current settings each call,
    mirroring app.modules.agent.llm.build_llm_provider."""
    settings = get_settings()
    return RazorpayAdapter(
        key_id=settings.RAZORPAY_KEY_ID,
        key_secret=settings.RAZORPAY_KEY_SECRET,
        api_base_url=settings.RAZORPAY_API_BASE_URL,
    )
