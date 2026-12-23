"""Attach passkeys to Home Assistant's auth manager.

Core only builds login providers and MFA modules from its own package and from
configuration.yaml. It has no API for custom integrations, so both are added to the
manager's private registries. The password provider always stays in place.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from .const import ATTRIBUTION_TEXT, DOMAIN, MFA_MODULE_NAME, PROVIDER_TYPE

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .application import WebAuthnService
    from .auth_provider import PasskeyAuthProvider
    from .infrastructure import CredentialRepository
    from .mfa_provider import PasskeyMfaAuthModule
    from .runtime import PasskeyRuntime

_LOGGER = logging.getLogger(__name__)
_PROVIDER_KEY = (PROVIDER_TYPE, None)


def attach_provider(
    hass: HomeAssistant, repository: CredentialRepository, webauthn: WebAuthnService
) -> PasskeyAuthProvider:
    """Offer passkeys next to the password on the sign-in page."""
    from .auth_provider import PasskeyAuthProvider

    provider = PasskeyAuthProvider(
        hass=hass,
        store=hass.auth._store,
        config={"type": PROVIDER_TYPE},
        repository=repository,
        webauthn_service=webauthn,
    )
    hass.auth._providers[_PROVIDER_KEY] = provider
    _LOGGER.info("Passkey sign-in is ready for %s. %s", webauthn.rp_id, ATTRIBUTION_TEXT)
    return provider


def attach_mfa_module(
    hass: HomeAssistant,
    repository: CredentialRepository,
    provider: PasskeyAuthProvider,
) -> PasskeyMfaAuthModule | None:
    """Offer passkeys as the second step after a password.

    Passwordless sign-in works without it, so a changed Core only costs this part.
    """
    modules: Any = getattr(hass.auth, "_mfa_modules", None)
    if not isinstance(modules, dict) or DOMAIN in modules:
        _LOGGER.warning("Passkeys are unavailable as a second factor on this Core")
        return None
    try:
        from .mfa_provider import PasskeyMfaAuthModule

        module = PasskeyMfaAuthModule(
            hass,
            {"type": DOMAIN, "name": MFA_MODULE_NAME},
            repository,
            provider,
        )
    except Exception:  # noqa: BLE001 - private Core API, sign-in must keep working
        _LOGGER.warning(
            "Passkeys are unavailable as a second factor on this Core", exc_info=True
        )
        return None
    modules[DOMAIN] = module
    return module


def detach(hass: HomeAssistant, runtime: PasskeyRuntime) -> None:
    """Remove what was attached, but nothing that replaced it since."""
    for registry, key, item in (
        (hass.auth._providers, _PROVIDER_KEY, runtime.provider),
        (getattr(hass.auth, "_mfa_modules", {}), DOMAIN, runtime.mfa_module),
    ):
        if item is not None and registry.get(key) is item:
            del registry[key]
