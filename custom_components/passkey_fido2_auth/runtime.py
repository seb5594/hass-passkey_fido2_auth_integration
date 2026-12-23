"""State of the loaded config entry, shared by views, services, and dialogs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable

from .const import DATA_RUNTIME, DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .application import AppSignIns, WebAuthnService
    from .auth_provider import PasskeyAuthProvider
    from .infrastructure import CredentialRepository
    from .mfa_provider import PasskeyMfaAuthModule


@dataclass
class PasskeyRuntime:
    """Everything that belongs to one loaded config entry."""

    repository: CredentialRepository
    provider: PasskeyAuthProvider
    mfa_module: PasskeyMfaAuthModule | None
    stop_listening: Callable[[], None]
    app_sign_ins: AppSignIns | None  # nothing unless an administrator allowed it
    _preparation: Any = field(default=None, repr=False)

    @property
    def webauthn(self) -> WebAuthnService:
        """Return the service for the current settings."""
        return self.provider.webauthn_service

    def apply(self, webauthn: WebAuthnService, app_sign_ins: AppSignIns | None) -> None:
        """Use changed settings from the next request on."""
        self.provider.webauthn_service = webauthn
        self.app_sign_ins = app_sign_ins
        self._preparation = None

    def prepare_verification(self, hass: HomeAssistant) -> None:
        """Load the cryptography while the user is still reaching for the key."""
        if self._preparation is None:
            self._preparation = hass.async_add_executor_job(self.webauthn.prepare)


def get_runtime(hass: HomeAssistant) -> PasskeyRuntime | None:
    """Return the current state, or None while no entry is loaded."""
    return hass.data.get(DOMAIN, {}).get(DATA_RUNTIME)
