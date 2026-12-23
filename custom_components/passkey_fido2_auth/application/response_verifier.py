"""Check browser responses with Yubico's fido2 library.

Home Assistant pins the cryptography package, and that decides which fido2 release
can be installed: 0.9.3 on some older Core releases, 2.x on current ones. This is
the only module that knows about their differences. What just the newest releases
check is repeated here, so that every Core release is equally strict.
"""

from __future__ import annotations

import inspect
import json
from typing import Any, Iterable, Mapping
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from fido2 import cbor
from fido2.cose import CoseKey
from fido2.server import Fido2Server
from fido2.webauthn import (
    PublicKeyCredentialRpEntity,
    PublicKeyCredentialUserEntity,
    UserVerificationRequirement,
)

from ..domain import (
    VerifiedRegistration,
    VerifiedSignIn,
    from_base64url,
    to_base64url,
)
from .algorithms import SIGNATURE_ALGORITHMS

try:  # fido2 1.0 and newer
    from fido2.webauthn import (
        AttestationObject,
        AttestedCredentialData,
        AuthenticatorData,
        CollectedClientData,
    )
except ImportError:
    from fido2.client import ClientData as CollectedClientData
    from fido2.ctap2 import (
        AttestationObject,
        AttestedCredentialData,
        AuthenticatorData,
    )

try:  # fido2 2.3 and newer
    from fido2.server import reject_cross_origin

    _EMBEDDING_POLICY: dict[str, Any] = {"verify_top_origin": reject_cross_origin}
except ImportError:
    _EMBEDDING_POLICY = {}

# fido2 2.0 reads the browser's JSON, older releases expect the decoded parts.
_READS_BROWSER_JSON = (
    "response" in inspect.signature(Fido2Server.register_complete).parameters
)

_RAW_ID = "rawId"
_BACKED_UP = 0x10  # authenticator data flag "BS"
_COSE_ALGORITHM = 3
_MAX_CREDENTIAL_ID_LENGTH = 1023

# The library wants a user to start a registration, but never checks it.
_ANY_USER = PublicKeyCredentialUserEntity(id=b"user", name="user")


class ResponseVerifier:
    """Verifies registrations and sign-ins for one relying party."""

    def __init__(
        self,
        rp_id: str,
        allowed_origins: Iterable[str],
        require_user_verification: bool,
    ) -> None:
        origins = frozenset(allowed_origins)
        self._server = Fido2Server(
            PublicKeyCredentialRpEntity(id=rp_id, name=rp_id),
            verify_origin=lambda origin: origin in origins,
            **_EMBEDDING_POLICY,
        )
        self._user_verification = (
            UserVerificationRequirement.REQUIRED
            if require_user_verification
            else UserVerificationRequirement.PREFERRED
        )

    def verify_registration(
        self, response: Mapping[str, Any], challenge: bytes
    ) -> VerifiedRegistration:
        """Check a navigator.credentials.create() response and return its key."""
        parts = _decode(response, "clientDataJSON", "attestationObject")
        _reject_embedded_page(parts["clientDataJSON"])
        _, state = self._server.register_begin(
            _ANY_USER,
            challenge=challenge,
            user_verification=self._user_verification,
        )
        if _READS_BROWSER_JSON:
            auth_data = self._server.register_complete(state, _encode(parts))
        else:
            auth_data = self._server.register_complete(
                state,
                CollectedClientData(parts["clientDataJSON"]),
                AttestationObject(parts["attestationObject"]),
            )

        key = auth_data.credential_data
        if key.public_key[_COSE_ALGORITHM] not in SIGNATURE_ALGORITHMS:
            raise ValueError("The signature algorithm was not offered.")
        if not 0 < len(key.credential_id) <= _MAX_CREDENTIAL_ID_LENGTH:
            raise ValueError("The credential ID has an invalid length.")
        _require_usable_key(key.public_key)
        return VerifiedRegistration(
            credential_id=bytes(key.credential_id),
            public_key=cbor.encode(dict(key.public_key)),
            sign_count=auth_data.counter,
            aaguid=str(UUID(bytes=bytes(key.aaguid))),
            synced=_is_synced(auth_data),
        )

    def verify_sign_in(
        self,
        response: Mapping[str, Any],
        challenge: bytes,
        credential_id: bytes,
        public_key: bytes,
        last_sign_count: int,
    ) -> VerifiedSignIn:
        """Check a navigator.credentials.get() response against a stored key."""
        parts = _decode(response, "clientDataJSON", "authenticatorData", "signature")
        _reject_embedded_page(parts["clientDataJSON"])
        auth_data = AuthenticatorData(parts["authenticatorData"])
        stored_key = AttestedCredentialData.create(
            bytes(16), credential_id, CoseKey.parse(cbor.decode(public_key))
        )
        _, state = self._server.authenticate_begin(
            challenge=challenge, user_verification=self._user_verification
        )
        if _READS_BROWSER_JSON:
            self._server.authenticate_complete(state, [stored_key], _encode(parts))
        else:
            self._server.authenticate_complete(
                state,
                [stored_key],
                parts[_RAW_ID],
                CollectedClientData(parts["clientDataJSON"]),
                auth_data,
                parts["signature"],
            )

        _reject_cloned_key(auth_data.counter, last_sign_count)
        return VerifiedSignIn(
            sign_count=auth_data.counter, synced=_is_synced(auth_data)
        )


def _decode(response: Mapping[str, Any], *names: str) -> dict[str, bytes]:
    """Decode the parts that get checked and leave out everything else."""
    parts = {name: from_base64url(response["response"][name]) for name in names}
    parts[_RAW_ID] = from_base64url(response[_RAW_ID])
    return parts


def _encode(parts: Mapping[str, bytes]) -> dict[str, Any]:
    """Rebuild the browser's JSON, so the library sees the bytes checked here."""
    encoded = {name: to_base64url(value) for name, value in parts.items()}
    credential_id = encoded.pop(_RAW_ID)
    return {
        "id": credential_id,
        _RAW_ID: credential_id,
        "type": "public-key",
        "response": encoded,
    }


def _reject_embedded_page(client_data: bytes) -> None:
    """Refuse responses that were created inside a frame of another site."""
    content = json.loads(client_data.decode("utf-8"))
    if content.get("crossOrigin") or content.get("topOrigin"):
        raise ValueError("The response was created on an embedded page.")


def _require_usable_key(public_key: CoseKey) -> None:
    """Refuse a damaged key, which older releases store without a warning.

    A complete key rejects this signature, a damaged one cannot even be loaded.
    """
    try:
        public_key.verify(b"", b"")
    except InvalidSignature:
        return
    raise ValueError("The public key accepts any signature.")


def _reject_cloned_key(sign_count: int, last_sign_count: int) -> None:
    """Refuse a counter that went backwards; synced passkeys always send zero."""
    if (sign_count or last_sign_count) and sign_count <= last_sign_count:
        raise ValueError("The sign counter did not increase, the key may be a copy.")


def _is_synced(auth_data: Any) -> bool:
    return bool(int(auth_data.flags) & _BACKED_UP)
