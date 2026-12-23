"""Config flow checks executed against a genuine Home Assistant core."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER
from homeassistant.helpers import selector
from tests_support.passkey_integration import SETTINGS

from custom_components.passkey_fido2_auth.const import (
    AUTHENTICATOR_MODE_ALL,
    AUTHENTICATOR_MODE_EXTERNAL_KEYS,
    CONF_AUTHENTICATOR_MODE,
    DOMAIN,
)
from custom_components.passkey_fido2_auth.infrastructure.credential_repository import (
    CredentialRepository,
)


async def test_user_flow_creates_entry_with_valid_rp_configuration(hass) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data=SETTINGS,
    )

    assert result["type"] == "create_entry"
    assert result["title"] == "Passkey Auth (ha.example.com)"
    assert result["data"]["rp_id"] == "ha.example.com"
    assert result["data"]["allowed_origins"] == "https://ha.example.com"
    assert result["data"][CONF_AUTHENTICATOR_MODE] == AUTHENTICATOR_MODE_ALL


async def test_options_flow_saves_external_security_key_policy(hass) -> None:
    created = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data=SETTINGS,
    )
    entry = created["result"]

    options = await hass.config_entries.options.async_init(entry.entry_id)
    assert options["type"] == "form"

    saved = await hass.config_entries.options.async_configure(
        options["flow_id"],
        user_input={
            **SETTINGS,
            CONF_AUTHENTICATOR_MODE: AUTHENTICATOR_MODE_EXTERNAL_KEYS,
        },
    )

    assert saved["type"] == "create_entry"
    assert saved["data"][CONF_AUTHENTICATOR_MODE] == AUTHENTICATOR_MODE_EXTERNAL_KEYS


def test_authenticator_selector_falls_back_when_translations_are_unsupported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from custom_components.passkey_fido2_auth.config_flow import (
        _authenticator_selector,
    )

    if not (
        hasattr(selector, "SelectSelector")
        and hasattr(selector, "SelectSelectorConfig")
        and hasattr(selector, "SelectSelectorMode")
        and hasattr(selector.SelectSelectorMode, "DROPDOWN")
    ):
        # The oldest Core releases do not have a dropdown selector at all.
        assert _authenticator_selector()("all") == "all"
        return

    current_selector = selector.SelectSelector

    def legacy_selector(config):
        if "translation_key" in config:
            raise vol.Invalid("translation_key is not supported by this Core")
        return current_selector(config)

    monkeypatch.setattr(selector, "SelectSelector", legacy_selector)

    authenticator_selector = _authenticator_selector()

    assert authenticator_selector("all") == "all"
    assert authenticator_selector.config["options"] == [
        {"value": "all", "label": "Allow all passkeys"},
        {
            "value": "external_keys",
            "label": "External security keys only",
        },
    ]


@pytest.mark.parametrize(
    "field, value, error",
    [
        ("allowed_origins", "http://ha.example.com", "invalid_origin"),
        ("allowed_origins", "https://ha.example.com, ha.example.com", "invalid_origin"),
        ("allowed_origins", " , ", "invalid_origin"),
        ("rp_id", "192.168.1.10", "invalid_rp_id"),
        ("rp_id", "https://ha.example.com", "invalid_rp_id"),
    ],
)
async def test_settings_no_browser_accepts_are_explained(
    hass, field: str, value: str, error: str
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={**SETTINGS, field: value}
    )

    assert result["type"] == "form"
    assert result["errors"] == {field: error}


async def test_dialog_suggests_the_public_address_and_a_pin(hass) -> None:
    """A lost security key must not be enough to sign in on new installations."""
    await _async_set_external_url(hass, "https://Home.Example.org:443")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    assert result["data_schema"]({}) == {
        **SETTINGS,
        "rp_id": "home.example.org",
        "allowed_origins": "https://home.example.org",
        "require_user_verification": True,
    }


async def _async_set_external_url(hass, url: str) -> None:
    if hasattr(hass.config, "async_update"):
        await hass.config.async_update(external_url=url)
    else:
        hass.config.external_url = url


async def test_only_one_configuration_is_possible(hass) -> None:
    for expected in ("create_entry", "abort"):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}, data=SETTINGS
        )
        assert result["type"] == expected


async def test_repository_imports_credentials_from_legacy_domain_store(
    hass, monkeypatch: pytest.MonkeyPatch
) -> None:
    from custom_components.passkey_fido2_auth.infrastructure import (
        credential_repository,
    )

    new_store = Mock()
    new_store.async_load = AsyncMock(return_value=None)
    new_store.async_save = AsyncMock()
    legacy_data = {
        "credentials": [
            {
                "credential_id": "legacy-id",
                "public_key": "legacy-public-key",
                "user_id": "home-assistant-user",
                "username": "sebastian",
                "label": "Existing YubiKey",
            }
        ]
    }
    legacy_store = Mock()
    legacy_store.async_load = AsyncMock(return_value=legacy_data)
    stores = [new_store, legacy_store]
    monkeypatch.setattr(credential_repository, "Store", Mock(side_effect=stores))

    repository = CredentialRepository(hass)
    await repository.async_load()

    credential = repository.get_by_credential_id("legacy-id")
    assert credential is not None
    assert credential.user_id == "home-assistant-user"
    new_store.async_save.assert_awaited_once()
    assert (
        new_store.async_save.await_args.args[0]["credentials"][0]["credential_id"]
        == "legacy-id"
    )
