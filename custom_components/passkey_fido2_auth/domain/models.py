"""Domain models for registered passkeys and the ceremonies around them."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from typing import Any

from .passkey_storage import PasskeyStorage, recognise_storage


class PasskeyDomainError(Exception):
    """A passkey operation was refused.

    ``code`` tells a client what to explain to the user; the message is for logs.
    """

    def __init__(self, message: str, code: str = "verification_failed") -> None:
        super().__init__(message)
        self.code = code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class StoredPasskeyCredential:
    """A registered passkey, for example on a YubiKey or in a password manager.

    ``discoverable`` and ``synced`` stay ``None`` until an authenticator reports
    them. Passkeys from older releases catch up on their next sign-in.
    """

    credential_id: str  # base64url
    public_key: str  # COSE key, base64url
    user_id: str  # Home Assistant user.id
    username: str
    label: str
    sign_count: int = 0
    transports: list[str] = field(default_factory=list)
    aaguid: str = ""
    attachment: str = ""  # "platform" or "cross-platform", as the browser reports it
    discoverable: bool | None = None  # the authenticator can list it on its own
    synced: bool | None = None  # its provider copies it to other devices
    created_at: str = field(default_factory=_now)
    last_used_at: str | None = None

    @property
    def storage(self) -> PasskeyStorage:
        """Return where this passkey is kept, as far as it can be told."""
        return recognise_storage(self.aaguid, self.transports, self.attachment)

    def record_use(self, sign_in: VerifiedSignIn) -> None:
        """Keep what a successful sign-in revealed about the authenticator."""
        self.sign_count = sign_in.sign_count
        self.synced = sign_in.synced
        self.discoverable = sign_in.discoverable or self.discoverable
        self.last_used_at = _now()

    def to_dict(self) -> dict[str, Any]:
        """Serialize for Home Assistant's storage."""
        return asdict(self)

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize for clients, without key material."""
        storage = self.storage
        return {
            "credential_id": self.credential_id,
            "user_id": self.user_id,
            "username": self.username,
            "label": self.label,
            "provider": storage.provider,
            "storage": storage.kind,
            "discoverable": self.discoverable,
            "synced": self.synced,
            "sign_count": self.sign_count,
            "transports": list(self.transports),
            "aaguid": self.aaguid,
            "created_at": self.created_at,
            "last_used_at": self.last_used_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StoredPasskeyCredential:
        """Restore from storage and ignore fields of other releases."""
        known = {item.name for item in fields(cls)}
        return cls(
            **{
                "username": "",
                "label": "Security Key",
                **{name: value for name, value in data.items() if name in known},
            }
        )


@dataclass(frozen=True)
class VerifiedRegistration:
    """A new key whose registration passed every check."""

    credential_id: bytes
    public_key: bytes  # COSE key
    sign_count: int
    aaguid: str
    synced: bool


@dataclass(frozen=True)
class VerifiedSignIn:
    """What a genuine authenticator reported during a sign-in."""

    sign_count: int
    synced: bool
    discoverable: bool | None = None


@dataclass(frozen=True)
class AuthChallenge:
    """Single-use challenge bound to one registration or sign-in."""

    challenge_id: str
    challenge_bytes: bytes
    expires_at_monotonic: float
    user_id: str | None = None
    names_credentials: bool = False  # the browser was told which passkeys to use
