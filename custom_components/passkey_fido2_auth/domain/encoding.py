"""The base64url text form WebAuthn uses for bytes in JSON."""

from __future__ import annotations

from base64 import urlsafe_b64decode, urlsafe_b64encode


def to_base64url(value: bytes) -> str:
    """Encode bytes without padding, as browsers do."""
    return urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def from_base64url(value: str) -> bytes:
    """Decode text with or without padding."""
    return urlsafe_b64decode(value + "=" * (-len(value) % 4))
