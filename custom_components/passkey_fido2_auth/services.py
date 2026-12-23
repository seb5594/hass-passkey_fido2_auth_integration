"""Services that let administrators look after the passkeys of all users."""

from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError, Unauthorized, UnknownUser
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .const import ATTRIBUTION_TEXT, DOMAIN
from .runtime import get_runtime

try:
    from homeassistant.core import SupportsResponse
except ImportError:  # Core before 2023.7 has no services with a response
    SupportsResponse = None

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall

    from .runtime import PasskeyRuntime

SERVICE_LIST = "list_credentials"
SERVICE_REVOKE = "revoke_credential"


def async_register_services(hass: HomeAssistant) -> None:
    """Register the services for administrators only."""

    def runtime() -> PasskeyRuntime:
        current = get_runtime(hass)
        if current is None:
            raise HomeAssistantError("The passkey integration is not loaded.")
        return current

    async def list_credentials(call: ServiceCall) -> dict[str, Any]:
        repository = runtime().repository
        await repository.async_load()
        user_id = call.data.get("user_id")
        credentials = (
            repository.list_for_user(user_id) if user_id else repository.list_all()
        )
        return {
            "credentials": [item.to_public_dict() for item in credentials],
            "attribution": ATTRIBUTION_TEXT,
        }

    async def revoke_credential(call: ServiceCall) -> None:
        current = runtime()
        credential_id = call.data["credential_id"]
        if current.mfa_module is None:
            await current.repository.async_remove(credential_id)
        elif (
            await current.mfa_module.async_remove_credential(credential_id)
            == "protected"
        ):
            raise HomeAssistantError(
                "Disable Passkey / WebAuthn MFA or register another passkey before "
                "revoking this one."
            )

    if SupportsResponse is not None:
        _register_with_response(
            hass,
            SERVICE_LIST,
            list_credentials,
            vol.Schema({vol.Optional("user_id"): cv.string}),
        )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_REVOKE,
        revoke_credential,
        vol.Schema({vol.Required("credential_id"): cv.string}),
    )


def _register_with_response(
    hass: HomeAssistant, service: str, handler: Any, schema: vol.Schema
) -> None:
    supports_response = SupportsResponse.ONLY
    parameters = inspect.signature(async_register_admin_service).parameters
    if "supports_response" in parameters:
        async_register_admin_service(
            hass,
            DOMAIN,
            service,
            handler,
            schema,
            supports_response=supports_response,
        )
        return
    # Some Core releases support responses, but not for admin services.
    hass.services.async_register(
        DOMAIN,
        service,
        _admin_only(hass, handler),
        schema=schema,
        supports_response=supports_response,
    )


def _admin_only(hass: HomeAssistant, handler: Any) -> Any:
    """Repeat the check of Core's admin helper for services with a response."""

    async def guarded(call: ServiceCall) -> Any:
        if call.context.user_id:
            user = await hass.auth.async_get_user(call.context.user_id)
            if user is None:
                raise UnknownUser(context=call.context)
            if not user.is_admin:
                raise Unauthorized(context=call.context)
        return await handler(call)

    return guarded
