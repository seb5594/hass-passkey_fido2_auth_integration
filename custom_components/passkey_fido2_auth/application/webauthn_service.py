"""Registration and sign-in ceremonies of the WebAuthn relying party."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Mapping, Sequence

from ..const import (
    AUTHENTICATOR_MODE_ALL,
    AUTHENTICATOR_MODE_EXTERNAL_KEYS,
    BROWSER_TIMEOUT_SECONDS,
    CHALLENGE_TTL_SECONDS,
)
from ..domain import (
    PasskeyDomainError,
    StoredPasskeyCredential,
    VerifiedSignIn,
    from_base64url,
    to_base64url,
)
from .algorithms import SIGNATURE_ALGORITHMS
from .challenge_store import ChallengeStore

if TYPE_CHECKING:
    from .response_verifier import ResponseVerifier

_EXTERNAL_KEY = "cross-platform"


class WebAuthnService:
    """Creates requests for the browser and checks what comes back.

    Creating the service and its requests costs next to nothing. The cryptography
    behind the checks is loaded with ``prepare`` or on first use.
    """

    def __init__(
        self,
        rp_id: str,
        rp_name: str,
        allowed_origins: Sequence[str],
        require_user_verification: bool = False,
        authenticator_mode: str = AUTHENTICATOR_MODE_ALL,
    ) -> None:
        self.rp_id = rp_id
        self.rp_name = rp_name
        self.allowed_origins = list(allowed_origins)
        self.require_user_verification = require_user_verification
        self.external_keys_only = authenticator_mode == AUTHENTICATOR_MODE_EXTERNAL_KEYS
        # Kept apart, so that anonymous visitors cannot push out a registration.
        self._registrations = ChallengeStore(CHALLENGE_TTL_SECONDS)
        self._sign_ins = ChallengeStore(CHALLENGE_TTL_SECONDS)
        self._verifier: ResponseVerifier | None = None

    def prepare(self) -> ResponseVerifier:
        """Load the verification library; call this from the executor."""
        if self._verifier is None:
            from .response_verifier import ResponseVerifier

            self._verifier = ResponseVerifier(
                rp_id=self.rp_id,
                allowed_origins=self.allowed_origins,
                require_user_verification=self.require_user_verification,
            )
        return self._verifier

    def begin_registration(
        self,
        user_id: str,
        username: str,
        existing_credentials: Sequence[StoredPasskeyCredential],
        security_key: bool = False,
        discoverable: bool = True,
    ) -> tuple[str, dict[str, Any]]:
        """Create the options for navigator.credentials.create().

        A discoverable passkey is stored on the authenticator itself. Only then
        does it show up in password managers and in Yubico Authenticator, and only
        then can it sign in without a username. Old security keys without storage
        need ``discoverable=False``, which external-key mode supports.

        ``security_key`` skips the passkey providers of the device and asks for
        the model of the key. Browsers show an extra notice for that, so it is not
        requested by default.
        """
        security_key = security_key or self.external_keys_only
        discoverable = discoverable or not self.external_keys_only
        challenge = self._registrations.issue(user_id=user_id)

        selection = {
            "residentKey": "required" if discoverable else "discouraged",
            "requireResidentKey": discoverable,
            "userVerification": self._user_verification,
        }
        options = {
            "rp": {"id": self.rp_id, "name": self.rp_name},
            "user": {
                "id": to_base64url(user_id.encode("utf-8")),
                "name": username,
                "displayName": username,
            },
            "challenge": to_base64url(challenge.challenge_bytes),
            "pubKeyCredParams": [
                {"type": "public-key", "alg": algorithm}
                for algorithm in SIGNATURE_ALGORITHMS
            ],
            "timeout": BROWSER_TIMEOUT_SECONDS * 1000,
            "excludeCredentials": _descriptors(existing_credentials),
            "authenticatorSelection": selection,
            "attestation": "none",
            "extensions": {"credProps": True},
        }
        if security_key:
            selection["authenticatorAttachment"] = _EXTERNAL_KEY
            options["attestation"] = "direct"
            options["hints"] = ["security-key"]
        return challenge.challenge_id, options

    def complete_registration(
        self,
        challenge_id: str,
        user_id: str,
        username: str,
        response: Mapping[str, Any],
    ) -> StoredPasskeyCredential:
        """Verify a new passkey. The caller names and stores it."""
        challenge = self._registrations.consume(challenge_id)
        if challenge.user_id != user_id:
            raise PasskeyDomainError("The registration belongs to another user.")
        self._require_accepted_key(response)
        try:
            registration = self.prepare().verify_registration(
                response, challenge.challenge_bytes
            )
        except Exception as err:
            raise PasskeyDomainError(f"Passkey registration failed: {err}") from err

        return StoredPasskeyCredential(
            credential_id=to_base64url(registration.credential_id),
            public_key=to_base64url(registration.public_key),
            user_id=user_id,
            username=username,
            label="",
            sign_count=registration.sign_count,
            transports=_reported_transports(response),
            aaguid=registration.aaguid,
            attachment=_reported_attachment(response),
            discoverable=_reported_discoverable(response),
            synced=registration.synced,
        )

    def begin_authentication(
        self, allowed_credentials: Sequence[StoredPasskeyCredential] = ()
    ) -> tuple[str, dict[str, Any]]:
        """Create the options for navigator.credentials.get().

        Without credentials every authenticator offers its own passkeys. Only
        external-key mode passes the credentials of one named account, because
        keys without storage cannot answer otherwise. Callers must never pass
        credentials of accounts the visitor did not name.
        """
        named_credentials = allowed_credentials if self.external_keys_only else ()
        challenge = self._sign_ins.issue(names_credentials=bool(named_credentials))
        options: dict[str, Any] = {
            "challenge": to_base64url(challenge.challenge_bytes),
            "timeout": BROWSER_TIMEOUT_SECONDS * 1000,
            "rpId": self.rp_id,
            "userVerification": self._user_verification,
        }
        if self.external_keys_only:
            options["hints"] = ["security-key"]
        if named_credentials:
            options["allowCredentials"] = _descriptors(named_credentials)
        return challenge.challenge_id, options

    def complete_authentication(
        self,
        challenge_id: str,
        response: Mapping[str, Any],
        credential: StoredPasskeyCredential,
    ) -> VerifiedSignIn:
        """Verify that the owner of a registered passkey answered the challenge."""
        challenge = self._sign_ins.consume(challenge_id)
        self._require_accepted_key(response)
        try:
            sign_in = self.prepare().verify_sign_in(
                response,
                challenge.challenge_bytes,
                credential_id=from_base64url(credential.credential_id),
                public_key=from_base64url(credential.public_key),
                last_sign_count=credential.sign_count,
            )
        except Exception as err:
            raise PasskeyDomainError(f"Passkey sign-in failed: {err}") from err

        # An authenticator that answers without being told an ID can list it.
        return VerifiedSignIn(
            sign_count=sign_in.sign_count,
            synced=sign_in.synced,
            discoverable=None if challenge.names_credentials else True,
        )

    @property
    def _user_verification(self) -> str:
        return "required" if self.require_user_verification else "preferred"

    def _require_accepted_key(self, response: Mapping[str, Any]) -> None:
        if self.external_keys_only and _reported_attachment(response) != _EXTERNAL_KEY:
            raise PasskeyDomainError(
                "This configuration accepts only external security keys.",
                code="external_key_required",
            )


def _descriptors(
    credentials: Sequence[StoredPasskeyCredential],
) -> list[dict[str, str]]:
    """List credentials for the browser.

    Transports are left out on purpose: stored values can be outdated and would
    steer the browser away from password managers.
    """
    return [
        {"type": "public-key", "id": credential.credential_id}
        for credential in credentials
    ]


def _reported_attachment(response: Mapping[str, Any]) -> str:
    attachment = response.get("authenticatorAttachment")
    return attachment if attachment in ("platform", _EXTERNAL_KEY) else ""


def _reported_transports(response: Mapping[str, Any]) -> list[str]:
    transports = response["response"].get("transports")
    if not isinstance(transports, list):
        return []
    return [item[:32] for item in transports[:10] if isinstance(item, str)]


def _reported_discoverable(response: Mapping[str, Any]) -> bool | None:
    """Return the browser's credProps answer, if it gave one."""
    results = response.get("clientExtensionResults")
    properties = results.get("credProps") if isinstance(results, dict) else None
    stored = properties.get("rk") if isinstance(properties, dict) else None
    return stored if isinstance(stored, bool) else None
