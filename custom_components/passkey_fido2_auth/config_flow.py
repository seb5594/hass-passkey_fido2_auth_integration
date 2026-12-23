"""Setup and options dialog of the passkey integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    AUTHENTICATOR_MODE_ALL,
    AUTHENTICATOR_MODE_EXTERNAL_KEYS,
    CONF_ALLOW_APP_SIGN_IN,
    CONF_ALLOWED_ORIGINS,
    CONF_AUTHENTICATOR_MODE,
    CONF_REQUIRE_USER_VERIFICATION,
    CONF_RP_ID,
    CONF_RP_NAME,
    DEFAULT_RP_NAME,
    DOMAIN,
)
from .domain import is_domain, is_secure_origin
from .runtime import get_runtime
from .settings import PasskeySettings

try:
    from homeassistant.helpers import selector
except ImportError:  # Older Core versions retain the same enum dropdown via vol.In.
    selector = None

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.data_entry_flow import FlowResult

_FALLBACK_URL = "https://homeassistant.local"


def _instance_url(hass: HomeAssistant) -> str:
    """Return the address of this instance, preferably the public one."""
    try:
        from homeassistant.helpers.network import NoURLAvailableError, get_url
    except ImportError:  # Core before 0.110 knows only one address
        return getattr(hass.config.api, "base_url", _FALLBACK_URL)

    for wanted in ({"allow_internal": False}, {}):
        try:
            return get_url(hass, **wanted)
        except NoURLAvailableError:
            continue
    return _FALLBACK_URL


def _suggested_settings(hass: HomeAssistant) -> PasskeySettings:
    """Derive the settings of a new setup from the address of this instance.

    User verification is on: without it, a security key signs in whoever found it.
    """
    url = _instance_url(hass)
    if not is_domain(urlsplit(url).hostname or ""):
        url = _FALLBACK_URL
    return PasskeySettings.from_dict(
        {
            CONF_RP_ID: urlsplit(url).hostname,
            CONF_RP_NAME: DEFAULT_RP_NAME,
            CONF_ALLOWED_ORIGINS: url,
            CONF_REQUIRE_USER_VERIFICATION: True,
        }
    )


def _authenticator_selector() -> Any:
    """Build the authenticator selector, including on older Core releases."""
    if (
        selector is None
        or not hasattr(selector, "SelectSelector")
        or not hasattr(selector, "SelectSelectorConfig")
        or not hasattr(selector, "SelectSelectorMode")
        or not hasattr(selector.SelectSelectorMode, "DROPDOWN")
    ):
        return vol.In((AUTHENTICATOR_MODE_ALL, AUTHENTICATOR_MODE_EXTERNAL_KEYS))

    options = [AUTHENTICATOR_MODE_ALL, AUTHENTICATOR_MODE_EXTERNAL_KEYS]
    config = {
        "options": options,
        "mode": selector.SelectSelectorMode.DROPDOWN,
        "translation_key": CONF_AUTHENTICATOR_MODE,
    }
    try:
        return selector.SelectSelector(selector.SelectSelectorConfig(**config))
    except (vol.Invalid, TypeError):
        # Older Core versions validate selector options against a schema that
        # predates translation_key. Use explicit labels there; current versions
        # continue to get translated labels from the integration translations.
        legacy_config = {
            "options": [
                {"value": AUTHENTICATOR_MODE_ALL, "label": "Allow all passkeys"},
                {
                    "value": AUTHENTICATOR_MODE_EXTERNAL_KEYS,
                    "label": "External security keys only",
                },
            ],
            "mode": selector.SelectSelectorMode.DROPDOWN,
        }
        return selector.SelectSelector(selector.SelectSelectorConfig(**legacy_config))


def _build_schema(values: dict[str, Any]) -> vol.Schema:
    """Build the form with the given values filled in."""
    return vol.Schema(
        {
            vol.Required(CONF_RP_ID, default=values[CONF_RP_ID]): str,
            vol.Required(CONF_RP_NAME, default=values[CONF_RP_NAME]): str,
            vol.Required(
                CONF_ALLOWED_ORIGINS, default=values[CONF_ALLOWED_ORIGINS]
            ): str,
            vol.Optional(
                CONF_REQUIRE_USER_VERIFICATION,
                default=values[CONF_REQUIRE_USER_VERIFICATION],
            ): bool,
            vol.Optional(
                CONF_AUTHENTICATOR_MODE, default=values[CONF_AUTHENTICATOR_MODE]
            ): _authenticator_selector(),
            vol.Optional(
                CONF_ALLOW_APP_SIGN_IN, default=values[CONF_ALLOW_APP_SIGN_IN]
            ): bool,
        }
    )


def _find_errors(settings: PasskeySettings) -> dict[str, str]:
    """Return an error code for every field a browser would not accept."""
    errors: dict[str, str] = {}
    if not is_domain(settings.rp_id):
        errors[CONF_RP_ID] = "invalid_rp_id"
    if not settings.allowed_origins or not all(
        is_secure_origin(origin) for origin in settings.allowed_origins
    ):
        errors[CONF_ALLOWED_ORIGINS] = "invalid_origin"
    return errors


class PasskeyAuthConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up the integration. One entry serves all users."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Ask for the domain passkeys are bound to."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        values = _suggested_settings(self.hass).to_dict()
        errors: dict[str, str] = {}
        if user_input is not None:
            values.update(user_input)
            settings = PasskeySettings.from_dict(values)
            errors = _find_errors(settings)
            if not errors:
                return self.async_create_entry(
                    title=f"Passkey Auth ({settings.rp_id})", data=settings.to_dict()
                )

        return self.async_show_form(
            step_id="user", data_schema=_build_schema(values), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> PasskeyAuthOptionsFlow:
        """Return the dialog for changing the settings later."""
        return PasskeyAuthOptionsFlow(config_entry)


class PasskeyAuthOptionsFlow(config_entries.OptionsFlow):
    """Change the settings after setup."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Show the current settings and check the new ones."""
        current = PasskeySettings.from_entry(self._entry)
        values = current.to_dict()
        errors: dict[str, str] = {}
        if user_input is not None:
            values.update(user_input)
            settings = PasskeySettings.from_dict(values)
            errors = _find_errors(settings)
            if (
                not errors
                and settings.rp_id != current.rp_id
                and await self._async_passkeys_required_for_login()
            ):
                errors[CONF_RP_ID] = "rp_id_in_use"
            if not errors:
                return self.async_create_entry(title="", data=settings.to_dict())

        return self.async_show_form(
            step_id="init", data_schema=_build_schema(values), errors=errors
        )

    async def _async_passkeys_required_for_login(self) -> bool:
        """Whether users would be locked out if their passkeys stopped working."""
        runtime = get_runtime(self.hass)
        return bool(
            runtime
            and runtime.mfa_module
            and await runtime.mfa_module.async_has_enabled_users()
        )
