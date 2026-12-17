"""Access boundaries for services and the public login options endpoint."""

from __future__ import annotations

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import Unauthorized
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.passkey_fido2_auth.const import DATA_REPOSITORY, DOMAIN
from custom_components.passkey_fido2_auth.domain import StoredPasskeyCredential

LOGIN_OPTIONS_URL = "/api/passkey_fido2_auth/login/options"


async def _setup_integration(hass, authenticator_mode: str) -> None:
    for component in ("http", "auth"):
        components = hass.config.components
        for attr in ("_all_components", "_top_level_components"):
            tracked = getattr(components, attr, None)
            if isinstance(tracked, set):
                set.discard(tracked, component)
        if isinstance(components, set):
            set.discard(components, component)
        else:
            components.discard(component)
        assert await async_setup_component(hass, component, {})

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Passkey Auth (ha.example.com)",
        data={
            "rp_id": "ha.example.com",
            "rp_name": "Home Assistant",
            "allowed_origins": "https://ha.example.com",
            "require_user_verification": False,
            "authenticator_mode": authenticator_mode,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)


async def _password_provider(hass):
    provider = hass.auth.get_auth_provider("homeassistant", None)
    if provider is None:
        from homeassistant.auth.providers import auth_provider_from_config

        provider = await auth_provider_from_config(
            hass, hass.auth._store, {"type": "homeassistant"}
        )
        hass.auth._providers[(provider.type, provider.id)] = provider
    return provider


async def _user_with_passkey(hass, name: str, login_name: str, credential_id: str):
    """Create a user with a password login and one stored passkey."""
    user = await hass.auth.async_create_user(name)
    provider = await _password_provider(hass)
    await provider.async_add_auth(login_name, "correct horse")
    credentials = await provider.async_get_or_create_credentials(
        {"username": login_name}
    )
    await hass.auth.async_link_user(user, credentials)
    await hass.data[DOMAIN][DATA_REPOSITORY].async_add(
        StoredPasskeyCredential(
            credential_id=credential_id,
            public_key="dGVzdC1wdWJsaWMta2V5",
            user_id=user.id,
            username=name,
            label=f"{name} key",
        )
    )
    return user


def _allowed_ids(options: dict) -> list[str]:
    return [item["id"] for item in options["publicKey"].get("allowCredentials", [])]


@pytest.mark.parametrize("service", ["list_credentials", "revoke_credential"])
async def test_credential_services_reject_regular_users(hass, service) -> None:
    await _setup_integration(hass, "all")
    # Core makes the first created user the owner, so create that one first.
    await hass.auth.async_create_user("Owner", group_ids=["system-admin"])
    regular_user = await hass.auth.async_create_user(
        "Regular user", group_ids=["system-users"]
    )
    assert not regular_user.is_admin
    service_data = {"credential_id": "unknown"} if service == "revoke_credential" else {}

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            service,
            service_data,
            blocking=True,
            context=Context(user_id=regular_user.id),
            return_response=service == "list_credentials",
        )


async def test_credential_services_remain_available_to_admins(hass) -> None:
    await _setup_integration(hass, "all")
    admin = await hass.auth.async_create_user("Admin", group_ids=["system-admin"])

    response = await hass.services.async_call(
        DOMAIN,
        "list_credentials",
        {},
        blocking=True,
        context=Context(user_id=admin.id),
        return_response=True,
    )

    assert response["credentials"] == []


async def test_login_options_never_list_other_accounts(hass, hass_client) -> None:
    await _setup_integration(hass, "external_keys")
    await _user_with_passkey(hass, "Alice", "alice", "YWxpY2Uta2V5")
    await _user_with_passkey(hass, "Bob", "bob", "Ym9iLWtleQ")
    client = await hass_client()

    anonymous = await (await client.post(LOGIN_OPTIONS_URL)).json()
    named = await (
        await client.post(LOGIN_OPTIONS_URL, json={"username": " ALICE "})
    ).json()
    unknown = await (
        await client.post(LOGIN_OPTIONS_URL, json={"username": "mallory"})
    ).json()

    assert anonymous["username_lookup"] is True
    assert _allowed_ids(anonymous) == []
    assert _allowed_ids(named) == ["YWxpY2Uta2V5"]
    assert _allowed_ids(unknown) == []


async def test_login_options_ignore_usernames_in_discoverable_mode(
    hass, hass_client
) -> None:
    await _setup_integration(hass, "all")
    await _user_with_passkey(hass, "Alice", "alice", "YWxpY2Uta2V5")
    client = await hass_client()

    options = await (
        await client.post(LOGIN_OPTIONS_URL, json={"username": "alice"})
    ).json()

    assert options["username_lookup"] is False
    assert "allowCredentials" not in options["publicKey"]


async def test_login_options_scope_to_the_pending_mfa_user(hass, hass_client) -> None:
    await _setup_integration(hass, "external_keys")
    alice = await _user_with_passkey(hass, "Alice", "alice", "YWxpY2Uta2V5")
    await _user_with_passkey(hass, "Bob", "bob", "Ym9iLWtleQ")
    await hass.auth.async_enable_user_mfa(alice, DOMAIN, {})
    client = await hass_client()
    try:
        flow = await hass.auth.login_flow.async_init(
            ("homeassistant", None),
            context={"redirect_uri": "https://ha.example.com/?auth_callback=1"},
        )
        password_step = flow
        flow = await hass.auth.login_flow.async_configure(
            flow["flow_id"], {"username": "alice", "password": "correct horse"}
        )
        assert flow["step_id"] == "mfa"

        pending = await (
            await client.post(LOGIN_OPTIONS_URL, json={"flow_id": flow["flow_id"]})
        ).json()
        forged = await (
            await client.post(LOGIN_OPTIONS_URL, json={"flow_id": "not-a-flow"})
        ).json()
    finally:
        await hass.auth.async_disable_user_mfa(alice, DOMAIN)

    assert password_step["step_id"] == "init"
    assert _allowed_ids(pending) == ["YWxpY2Uta2V5"]
    assert _allowed_ids(forged) == []
