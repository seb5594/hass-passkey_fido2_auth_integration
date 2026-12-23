"""A security key in software that answers real WebAuthn ceremonies in tests.

It signs with genuine keys and returns the same JSON a browser sends, so tests can
exercise the actual verification instead of replacing it with a mock. Every part of
an answer can be forged on its own to play an attacker.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import struct
from typing import Any

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa

FLAG_USER_PRESENT = 0x01
FLAG_USER_VERIFIED = 0x04
FLAG_BACKUP_ELIGIBLE = 0x08
FLAG_BACKED_UP = 0x10
FLAG_ATTESTED_CREDENTIAL = 0x40
FLAG_EXTENSIONS = 0x80

ES256 = -7
EDDSA = -8
RS256 = -257

UNKNOWN_AAGUID = "00000000-0000-0000-0000-000000000000"


def to_base64url(value: bytes) -> str:
    """Encode bytes the way WebAuthn JSON does."""
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def encode_cbor(value: Any) -> bytes:
    """Encode the few CBOR types an attestation object needs."""
    if isinstance(value, int):
        return _cbor_head(0, value) if value >= 0 else _cbor_head(1, -1 - value)
    if isinstance(value, bytes):
        return _cbor_head(2, len(value)) + value
    if isinstance(value, str):
        encoded = value.encode("utf-8")
        return _cbor_head(3, len(encoded)) + encoded
    if isinstance(value, dict):
        return _cbor_head(5, len(value)) + b"".join(
            encode_cbor(key) + encode_cbor(item) for key, item in value.items()
        )
    raise TypeError(f"Unsupported CBOR type: {type(value).__name__}")


def _cbor_head(major_type: int, length: int) -> bytes:
    if length < 24:
        return bytes([major_type << 5 | length])
    if length < 0x100:
        return bytes([major_type << 5 | 24, length])
    return bytes([major_type << 5 | 25]) + struct.pack(">H", length)


class Es256Key:
    """The elliptic curve key almost every authenticator uses."""

    def __init__(self) -> None:
        self._key = ec.generate_private_key(ec.SECP256R1(), default_backend())

    def cose_key(self) -> dict[int, Any]:
        """Return the public key: type, algorithm, curve, x, and y."""
        point = self._key.public_key().public_numbers()
        return {
            1: 2,
            3: ES256,
            -1: 1,
            -2: point.x.to_bytes(32, "big"),
            -3: point.y.to_bytes(32, "big"),
        }

    def sign(self, message: bytes) -> bytes:
        """Return a DER encoded ECDSA signature."""
        return self._key.sign(message, ec.ECDSA(hashes.SHA256()))


class EddsaKey:
    """An Ed25519 key, which newer security keys prefer."""

    def __init__(self) -> None:
        self._key = ed25519.Ed25519PrivateKey.generate()

    def cose_key(self) -> dict[int, Any]:
        """Return the public key: type, algorithm, curve, and x."""
        public_key = self._key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        return {1: 1, 3: EDDSA, -1: 6, -2: public_key}

    def sign(self, message: bytes) -> bytes:
        """Return a raw Ed25519 signature."""
        return self._key.sign(message)


class Rs256Key:
    """An RSA key as Windows Hello creates it."""

    def __init__(self) -> None:
        self._key = rsa.generate_private_key(65537, 2048, default_backend())

    def cose_key(self) -> dict[int, Any]:
        """Return the public key: type, algorithm, modulus, and exponent."""
        numbers = self._key.public_key().public_numbers()
        return {
            1: 3,
            3: RS256,
            -1: numbers.n.to_bytes(256, "big"),
            -2: numbers.e.to_bytes(3, "big"),
        }

    def sign(self, message: bytes) -> bytes:
        """Return a PKCS #1 v1.5 signature."""
        return self._key.sign(message, padding.PKCS1v15(), hashes.SHA256())


KEY_TYPES = {ES256: Es256Key, EDDSA: EddsaKey, RS256: Rs256Key}


class SoftwareAuthenticator:
    """One credential on a virtual security key."""

    def __init__(
        self,
        rp_id: str,
        origin: str,
        *,
        algorithm: int = ES256,
        aaguid: str = UNKNOWN_AAGUID,
        user_verified: bool = True,
        synced: bool = False,
        attachment: str = "cross-platform",
        transports: tuple[str, ...] = ("nfc", "usb"),
    ) -> None:
        self.rp_id = rp_id
        self.origin = origin
        self.aaguid = aaguid
        self.attachment = attachment
        self.transports = transports
        self.credential_id = secrets.token_bytes(32)
        self.sign_count = 0
        self.flags = FLAG_USER_PRESENT
        if user_verified:
            self.flags |= FLAG_USER_VERIFIED
        if synced:
            self.flags |= FLAG_BACKUP_ELIGIBLE | FLAG_BACKED_UP
        self.key = KEY_TYPES[algorithm]()

    @property
    def credential_id_text(self) -> str:
        """Return the credential ID as WebAuthn JSON writes it."""
        return to_base64url(self.credential_id)

    def create(
        self,
        options: dict[str, Any],
        *,
        attestation: str = "none",
        **forged: Any,
    ) -> dict[str, Any]:
        """Answer ``navigator.credentials.create()``."""
        client_data = self.client_data("webauthn.create", options, forged)
        auth_data = forged.get("auth_data", self.auth_data(forged, credential=True))
        statement: dict[str, Any] = {}
        if attestation == "packed":
            statement = {
                "alg": self.key.cose_key()[3],
                "sig": self.sign(auth_data, client_data),
            }
        attestation_object = forged.get(
            "attestation_object",
            encode_cbor(
                {"fmt": attestation, "attStmt": statement, "authData": auth_data}
            ),
        )
        response = {
            **self._envelope(forged),
            "response": {
                "clientDataJSON": to_base64url(client_data),
                "attestationObject": to_base64url(attestation_object),
                "transports": list(self.transports),
            },
        }
        if options.get("extensions", {}).get("credProps"):
            stored = options["authenticatorSelection"]["requireResidentKey"]
            response["clientExtensionResults"] = {"credProps": {"rk": stored}}
        return response

    def get(self, options: dict[str, Any], **forged: Any) -> dict[str, Any]:
        """Answer ``navigator.credentials.get()``.

        The signature covers the forged values. Pass ``signature`` to forge that as
        well, or change the returned parts to tamper with them after signing.
        """
        self.sign_count += 1
        client_data = self.client_data("webauthn.get", options, forged)
        auth_data = self.auth_data(forged)
        signature = forged.get("signature", self.sign(auth_data, client_data))
        return {
            **self._envelope(forged),
            "response": {
                "clientDataJSON": to_base64url(client_data),
                "authenticatorData": to_base64url(auth_data),
                "signature": to_base64url(signature),
                "userHandle": None,
            },
        }

    def client_data(
        self, ceremony: str, options: dict[str, Any], forged: dict[str, Any]
    ) -> bytes:
        """Describe the ceremony like a browser; ``None`` removes a field."""
        content = {
            "type": ceremony,
            "challenge": options["challenge"],
            "origin": self.origin,
            "crossOrigin": False,
            **forged.get("client_data", {}),
        }
        return json.dumps(
            {name: value for name, value in content.items() if value is not None},
            separators=(",", ":"),
        ).encode("utf-8")

    def auth_data(self, forged: dict[str, Any], credential: bool = False) -> bytes:
        """Describe the state of the authenticator."""
        flags = forged.get("flags", self.flags)
        extensions = forged.get("extensions")
        if credential:
            flags |= FLAG_ATTESTED_CREDENTIAL
        if extensions:
            flags |= FLAG_EXTENSIONS
        return b"".join(
            (
                hashlib.sha256(forged.get("rp_id", self.rp_id).encode()).digest(),
                bytes([flags]),
                struct.pack(">I", forged.get("sign_count", self.sign_count)),
                self._attested_credential(forged) if credential else b"",
                encode_cbor(extensions) if extensions else b"",
            )
        )

    def sign(self, auth_data: bytes, client_data: bytes) -> bytes:
        """Sign an answer with the private key."""
        return self.key.sign(auth_data + hashlib.sha256(client_data).digest())

    def _attested_credential(self, forged: dict[str, Any]) -> bytes:
        credential_id = forged.get("credential_id", self.credential_id)
        return b"".join(
            (
                bytes.fromhex(self.aaguid.replace("-", "")),
                struct.pack(">H", len(credential_id)),
                credential_id,
                encode_cbor(forged.get("cose_key", self.key.cose_key())),
            )
        )

    def _envelope(self, forged: dict[str, Any]) -> dict[str, Any]:
        claimed_id = to_base64url(forged.get("credential_id", self.credential_id))
        return {
            "id": claimed_id,
            "rawId": claimed_id,
            "type": "public-key",
            "authenticatorAttachment": self.attachment,
        }
