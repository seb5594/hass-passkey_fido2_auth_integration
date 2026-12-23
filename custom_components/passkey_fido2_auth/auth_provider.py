"""Native Home Assistant AuthProvider & LoginFlow for passwordless WebAuthn login."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.auth.models import Credentials, UserMeta
from homeassistant.auth.providers import AUTH_PROVIDERS, AuthProvider, LoginFlow

from .const import PROVIDER_NAME, PROVIDER_TYPE
from .domain import PasskeyDomainError

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.data_entry_flow import FlowResult

    from .application import WebAuthnService
    from .infrastructure import CredentialRepository

_LOGGER = logging.getLogger(__name__)

# A real response has about one kilobyte. Anybody can submit one, so refuse to
# parse anything that is far larger.
_MAX_ASSERTION_LENGTH = 65_536
_PASSKEY_LOGIN_SCHEMA = vol.Schema(
    {
        vol.Required("challenge_id"): str,
        vol.Required("assertion"): str,
    }
)


@AUTH_PROVIDERS.register(PROVIDER_TYPE)
class PasskeyAuthProvider(AuthProvider):
    """Native Home Assistant Authentication Provider using FIDO2 / WebAuthn / YubiKey."""

    DEFAULT_TITLE = PROVIDER_NAME

    def __init__(
        self,
        hass: HomeAssistant,
        store: Any,
        config: dict[str, Any],
        repository: CredentialRepository | None = None,
        webauthn_service: WebAuthnService | None = None,
    ) -> None:
        super().__init__(hass, store, config)
        self.repository = repository
        self.webauthn_service = webauthn_service
        self._credential_lock = asyncio.Lock()

    @property
    def type(self) -> str:
        return PROVIDER_TYPE

    @property
    def name(self) -> str:
        return PROVIDER_NAME

    @property
    def support_mfa(self) -> bool:
        # FIDO2 / WebAuthn is already cryptographic multi-factor hardware auth
        return False

    async def async_login_flow(self, context: dict[str, Any] | None) -> LoginFlow:
        """Return an instance of the passwordless WebAuthn login flow."""
        return PasskeyLoginFlow(self)

    async def async_get_or_create_credentials(
        self, flow_result: dict[str, str]
    ) -> Credentials:
        """Link verified Passkey user to their existing Home Assistant user account."""
        ha_user_id = flow_result["user_id"]
        async with self._credential_lock:
            for credential in await self.async_credentials():
                if credential.data.get("user_id") == ha_user_id:
                    return credential

            # Registering a WebAuthn key stores its HA user ID in the
            # integration repository. Link the matching AuthProvider
            # credential to that existing user before Core issues an auth
            # code; otherwise Core would create a second user on first login.
            user = await self.hass.auth.async_get_user(ha_user_id)
            if user is None or not user.is_active:
                raise PasskeyDomainError(
                    "Associated Home Assistant user is missing or inactive."
                )

            credential = self.async_create_credentials({"user_id": ha_user_id})
            await self.hass.auth.async_link_user(user, credential)
            return credential

    async def async_user_meta_for_credentials(
        self, credentials: Credentials
    ) -> UserMeta:
        """Resolve UserMeta from the linked Home Assistant user."""
        ha_user_id = credentials.data["user_id"]
        user = await self.hass.auth.async_get_user(ha_user_id)
        return UserMeta(
            name=user.name if user else "Passkey User",
            is_active=user.is_active if user else False,
        )

    async def async_verify_assertion(self, challenge_id: str, assertion: str) -> str:
        """Verify a signed sign-in response and return the Home Assistant user ID."""
        if self.repository is None or self.webauthn_service is None:
            raise PasskeyDomainError("Passkey provider is not initialized.")

        response = _parse_assertion(assertion)
        await self.repository.async_load()
        credential = self.repository.get_by_credential_id(response["id"])
        if credential is None:
            raise PasskeyDomainError("This passkey is not registered.")

        user = await self.hass.auth.async_get_user(credential.user_id)
        if user is None or not user.is_active:
            raise PasskeyDomainError(
                "Associated Home Assistant user is missing or inactive."
            )

        sign_in = await self.hass.async_add_executor_job(
            self.webauthn_service.complete_authentication,
            challenge_id,
            response,
            credential,
        )
        await self.repository.async_record_use(credential, sign_in)
        return credential.user_id


def _parse_assertion(assertion: str) -> dict[str, Any]:
    """Return the browser's response if it at least names a passkey."""
    if len(assertion) > _MAX_ASSERTION_LENGTH:
        raise PasskeyDomainError("The passkey response is too large.")
    try:
        response = json.loads(assertion)
    except (ValueError, RecursionError) as err:
        raise PasskeyDomainError("The passkey response is not valid JSON.") from err
    if not isinstance(response, dict) or not isinstance(response.get("id"), str):
        raise PasskeyDomainError("The passkey response does not name a passkey.")
    return response


class PasskeyLoginFlow(LoginFlow):
    """LoginFlow presented on Home Assistant's native login screen."""

    _auth_provider: PasskeyAuthProvider

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle passkey assertion submission or render the passkey login step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            challenge_id = str(user_input.get("challenge_id", "")).strip()
            assertion_payload = str(user_input.get("assertion", "")).strip()
            try:
                user_id = await self._auth_provider.async_verify_assertion(
                    challenge_id, assertion_payload
                )
                return await self.async_finish({"user_id": user_id})
            except PasskeyDomainError as err:
                _LOGGER.warning("Passkey login rejected: %s", err)
                errors["base"] = "invalid_auth"

        return self.async_show_form(
            step_id="init",
            data_schema=_PASSKEY_LOGIN_SCHEMA,
            errors=errors,
        )
