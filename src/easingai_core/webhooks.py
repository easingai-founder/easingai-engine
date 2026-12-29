"""HMAC-SHA256 webhook signing and replay-resistant verification (stdlib only)."""

from __future__ import annotations

import hashlib
import hmac
import time

SIGNATURE_HEADER = "X-EasingAI-Signature-256"
TIMESTAMP_HEADER = "X-EasingAI-Timestamp"
DEFAULT_MAX_SKEW_SECONDS = 300


class WebhookVerificationError(ValueError):
    """Raised when an inbound webhook signature or timestamp fails verification."""


def sign_webhook_payload(
    *,
    payload: bytes,
    secret: str,
    timestamp: int | None = None,
) -> tuple[str, str]:
    """Return ``(signature_header_value, timestamp_str)`` for an outbound webhook."""
    if not secret:
        raise ValueError("Webhook signing secret must not be empty")
    ts = int(time.time()) if timestamp is None else int(timestamp)
    ts_str = str(ts)
    signed_message = ts_str.encode("ascii") + b"." + payload
    digest = hmac.new(secret.encode("utf-8"), signed_message, hashlib.sha256).hexdigest()
    return f"sha256={digest}", ts_str


def verify_webhook_signature(
    *,
    payload: bytes,
    secret: str,
    signature_header: str,
    timestamp_header: str,
    now: int | None = None,
    max_skew_seconds: int = DEFAULT_MAX_SKEW_SECONDS,
) -> None:
    """Verify HMAC-SHA256 signature and timestamp freshness in constant time."""
    if not secret:
        raise WebhookVerificationError("Webhook verification secret is not configured")
    if not signature_header.startswith("sha256="):
        raise WebhookVerificationError("Unsupported or missing signature scheme")
    try:
        ts = int(timestamp_header.strip())
    except ValueError as exc:
        raise WebhookVerificationError("Invalid webhook timestamp header") from exc

    checked_now = int(time.time()) if now is None else int(now)
    if abs(checked_now - ts) > max_skew_seconds:
        raise WebhookVerificationError("Webhook timestamp outside allowed skew window")

    expected, _ = sign_webhook_payload(payload=payload, secret=secret, timestamp=ts)
    if not hmac.compare_digest(expected, signature_header.strip()):
        raise WebhookVerificationError("Webhook signature mismatch")
