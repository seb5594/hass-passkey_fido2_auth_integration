"""Signature algorithms offered to authenticators."""

from __future__ import annotations

ES256 = -7
EDDSA = -8
RS256 = -257

# COSE identifiers in order of preference. Every authenticator supports one of
# them, and every fido2 release verifies all three correctly.
SIGNATURE_ALGORITHMS = (ES256, EDDSA, RS256)
