"""Home Assistant .storage persistence for registered passkeys."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from homeassistant.helpers.storage import Store

from ..const import LEGACY_STORAGE_KEY, STORAGE_KEY, STORAGE_VERSION
from ..domain import PasskeyDomainError, StoredPasskeyCredential, VerifiedSignIn

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

# Sign-ins only change counters and dates. Home Assistant writes pending data
# when it stops, so waiting a moment spares the disk and the person signing in.
_USAGE_SAVE_DELAY_SECONDS = 15


class CredentialRepository:
    """Keeps the registered passkeys of all users."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._legacy_store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, LEGACY_STORAGE_KEY
        )
        self._credentials: dict[str, StoredPasskeyCredential] = {}
        self._loaded = False
        self._load_lock = asyncio.Lock()

    @property
    def is_loaded(self) -> bool:
        """Whether credential storage has been read into memory."""
        return self._loaded

    async def async_load(self) -> None:
        """Load persisted credentials once, on first use rather than at startup."""
        if self._loaded:
            return
        async with self._load_lock:
            if not self._loaded:
                await self._async_load()

    async def _async_load(self) -> None:
        stored = await self._store.async_load()
        migrate = False
        if not stored or "credentials" not in stored:
            stored = await self._legacy_store.async_load()
            migrate = bool(stored and "credentials" in stored)
        for item in (stored or {}).get("credentials", []):
            credential = StoredPasskeyCredential.from_dict(item)
            self._credentials[credential.credential_id] = credential
        self._loaded = True
        if migrate:
            await self._async_save()

    def _serialize(self) -> dict[str, Any]:
        return {"credentials": [item.to_dict() for item in self.list_all()]}

    async def _async_save(self) -> None:
        await self._store.async_save(self._serialize())

    def list_all(self) -> list[StoredPasskeyCredential]:
        """Return every registered passkey."""
        return list(self._credentials.values())

    def list_for_user(self, user_id: str) -> list[StoredPasskeyCredential]:
        """Return the passkeys of one Home Assistant user."""
        return [item for item in self._credentials.values() if item.user_id == user_id]

    def get_by_credential_id(self, credential_id: str) -> StoredPasskeyCredential | None:
        """Look up a passkey by the ID its authenticator reports."""
        return self._credentials.get(credential_id)

    async def async_add(self, credential: StoredPasskeyCredential) -> None:
        """Store a new passkey and never replace an existing one.

        An authenticator chooses the credential ID. Accepting a known ID would let
        one user overwrite the passkey of another.
        """
        await self.async_load()
        if credential.credential_id in self._credentials:
            raise PasskeyDomainError(
                "This passkey is already registered.", code="already_registered"
            )
        self._credentials[credential.credential_id] = credential
        await self._async_save()

    async def async_rename(self, credential: StoredPasskeyCredential, label: str) -> None:
        """Give a registered passkey a new name."""
        credential.label = label
        await self._async_save()

    async def async_record_use(
        self, credential: StoredPasskeyCredential, sign_in: VerifiedSignIn
    ) -> None:
        """Remember a successful sign-in."""
        credential.record_use(sign_in)
        self._store.async_delay_save(self._serialize, _USAGE_SAVE_DELAY_SECONDS)

    async def async_remove(self, credential_id: str, user_id: str | None = None) -> bool:
        """Remove a passkey, optionally only if it belongs to the given user."""
        await self.async_load()
        credential = self._credentials.get(credential_id)
        if credential is None or user_id not in (None, credential.user_id):
            return False
        del self._credentials[credential_id]
        await self._async_save()
        return True
