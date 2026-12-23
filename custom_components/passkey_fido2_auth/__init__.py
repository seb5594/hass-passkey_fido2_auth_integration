"""Passwordless sign-in to Home Assistant with passkeys and security keys."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from .const import (
    DATA_ASSETS_URL,
    DATA_AUTHORIZE_PAGE,
    DATA_REPOSITORY,
    DATA_RUNTIME,
    DOMAIN,
    LOGIN_PAGE_PATH,
    PANEL_NAME,
    PANEL_URL_PATH,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

    from .application import AppSignIns, WebAuthnService
    from .settings import PasskeySettings

_LOGGER = logging.getLogger(__name__)

# Everything is set up in the user interface, so there is nothing to check in YAML.
CONFIG_SCHEMA = dict


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services; Core before 2021.6 also requires this function."""
    from .services import async_register_services

    async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Offer passkeys on the sign-in page and add the panel to manage them."""
    from homeassistant.components import panel_custom

    from .auth_manager import attach_mfa_module, attach_provider
    from .authorize_page import AuthorizePage
    from .infrastructure import CredentialRepository
    from .runtime import PasskeyRuntime
    from .settings import PasskeySettings

    domain_data = hass.data.setdefault(DOMAIN, {})
    # The repository outlives a reload, because it may still have to write.
    repository = domain_data.get(DATA_REPOSITORY) or CredentialRepository(hass)
    domain_data[DATA_REPOSITORY] = repository

    # Paths cannot be unregistered, so they are registered once per start.
    assets_url = domain_data.get(DATA_ASSETS_URL)
    if assets_url is None:
        assets_url = await _async_register_http(hass)
        domain_data[DATA_ASSETS_URL] = assets_url
        domain_data[DATA_AUTHORIZE_PAGE] = AuthorizePage(hass, assets_url)

    settings = PasskeySettings.from_entry(entry)
    provider = attach_provider(hass, repository, _create_service(settings))
    domain_data[DATA_RUNTIME] = PasskeyRuntime(
        repository=repository,
        provider=provider,
        mfa_module=attach_mfa_module(hass, repository, provider),
        stop_listening=entry.add_update_listener(_async_apply_options),
        app_sign_ins=_create_app_sign_ins(settings),
    )
    if not domain_data[DATA_AUTHORIZE_PAGE].attach():
        _LOGGER.warning(
            "This Core does not allow passkeys on its own sign-in page; open %s",
            LOGIN_PAGE_PATH,
        )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_NAME,
        module_url=f"{assets_url}/passkey-manager-panel.js",
        sidebar_title="Passkeys",
        sidebar_icon="mdi:key-chain",
        require_admin=False,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Remove passkeys from the sign-in page; the registered ones stay stored."""
    from homeassistant.components import frontend

    from .auth_manager import detach

    domain_data = hass.data[DOMAIN]
    runtime = domain_data[DATA_RUNTIME]
    if runtime.mfa_module and await runtime.mfa_module.async_has_enabled_users():
        # Core would silently accept the password alone from then on.
        _LOGGER.error(
            "Passkeys cannot be unloaded while users need them as a second factor. "
            "Disable Passkey / WebAuthn in the security settings of their profiles"
        )
        return False

    runtime.stop_listening()
    detach(hass, runtime)
    domain_data[DATA_AUTHORIZE_PAGE].detach()
    del domain_data[DATA_RUNTIME]
    frontend.async_remove_panel(hass, PANEL_URL_PATH)
    return True


async def _async_apply_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Use changed options right away, without interrupting anything else."""
    from .settings import PasskeySettings

    settings = PasskeySettings.from_entry(entry)
    hass.data[DOMAIN][DATA_RUNTIME].apply(
        _create_service(settings), _create_app_sign_ins(settings)
    )


def _create_service(settings: PasskeySettings) -> WebAuthnService:
    from .application import WebAuthnService

    return WebAuthnService(
        rp_id=settings.rp_id,
        rp_name=settings.rp_name,
        allowed_origins=settings.allowed_origins,
        require_user_verification=settings.require_user_verification,
        authenticator_mode=settings.authenticator_mode,
    )


def _create_app_sign_ins(settings: PasskeySettings) -> AppSignIns | None:
    from .application import AppSignIns

    return AppSignIns() if settings.allow_app_sign_in else None


async def _async_register_http(hass: HomeAssistant) -> str:
    """Register all pages and files and return the URL of the files."""
    from . import app_sign_in_views, http_views
    from .web_assets import async_register_assets, read_login_page

    assets_url = await async_register_assets(hass)
    login_page = await hass.async_add_executor_job(read_login_page, assets_url)
    hass.http.register_view(http_views.PasskeyLoginPageView(login_page))
    hass.http.register_view(http_views.PasskeyAndroidAssetLinksView())
    for view in (
        http_views.PasskeyLoginOptionsView,
        http_views.PasskeyRegisterOptionsView,
        http_views.PasskeyRegisterVerifyView,
        http_views.PasskeyCredentialsView,
        app_sign_in_views.PasskeyAppSignInsView,
        app_sign_in_views.PasskeyAppSignInView,
        app_sign_in_views.PasskeyOpenChromeView,
    ):
        hass.http.register_view(view(hass))
    return assets_url
