"""Names, details, and settings as the panel and the options dialog use them."""

from __future__ import annotations

import pytest
from tests_support.passkey_integration import (
    API,
    SETTINGS,
    async_can_sign_in,
    async_login_options,
    async_register,
    async_setup_passkeys,
    new_key,
)

from custom_components.passkey_fido2_auth.const import DOMAIN
from custom_components.passkey_fido2_auth.runtime import get_runtime

BITWARDEN = {
    "aaguid": "d548826e-79b4-db40-a3d8-11116f7e8349",
    "attachment": "platform",
    "synced": True,
    "transports": ("internal", "hybrid"),
}
YUBIKEY = {"aaguid": "2fc0579f-8113-47ea-b116-bb5a8db9202a"}


async def _async_list(client) -> list[dict]:
    response = await client.get(f"{API}/credentials")
    assert response.status == 200
    return (await response.json())["credentials"]


async def test_passkeys_are_named_after_their_provider(hass, hass_client) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()

    first = await async_register(client, new_key(**BITWARDEN))
    second = await async_register(client, new_key(**BITWARDEN))
    yubikey = await async_register(client, new_key(**YUBIKEY))
    unknown = await async_register(client, new_key(), fallback_label="Security key")

    assert first["label"] == "Bitwarden"
    assert (first["storage"], first["synced"]) == ("password_manager", True)
    assert second["label"] == "Bitwarden 2"
    assert yubikey["label"].startswith("YubiKey")
    assert (yubikey["storage"], yubikey["synced"]) == ("security_key", False)
    assert yubikey["discoverable"] is True
    assert unknown["label"] == "Security key"
    assert [item["label"] for item in await _async_list(client)] == [
        first["label"],
        second["label"],
        yubikey["label"],
        unknown["label"],
    ]


async def test_typed_name_wins_over_the_detected_one(hass, hass_client) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()

    credential = await async_register(client, new_key(**YUBIKEY), label="  Key ring ")

    assert credential["label"] == "Key ring"


async def test_passkeys_can_be_renamed_and_reset(hass, hass_client) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key(**BITWARDEN)
    await async_register(client, key)

    async def rename(label: str) -> str:
        response = await client.patch(
            f"{API}/credentials",
            json={"credential_id": key.credential_id_text, "label": label},
        )
        assert response.status == 200
        return (await response.json())["credential"]["label"]

    assert await rename("Family vault") == "Family vault"
    assert (await _async_list(client))[0]["label"] == "Family vault"
    assert await rename("  ") == "Bitwarden"
    assert await async_can_sign_in(client, key)


async def test_users_only_reach_their_own_passkeys(hass, hass_client) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key()
    await async_register(client, key)
    repository = get_runtime(hass).repository
    credential = repository.get_by_credential_id(key.credential_id_text)
    credential.user_id = (await hass.auth.async_create_user("Somebody else")).id
    body = {"credential_id": key.credential_id_text, "label": "Mine now"}

    assert await _async_list(client) == []
    assert (await client.patch(f"{API}/credentials", json=body)).status == 404
    assert (await client.delete(f"{API}/credentials", json=body)).status == 404
    assert repository.get_by_credential_id(key.credential_id_text) is credential
    assert credential.label != "Mine now"


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
async def test_strangers_cannot_manage_passkeys(
    hass, hass_client_no_auth, method: str
) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client_no_auth()

    assert (await getattr(client, method)(f"{API}/credentials")).status == 401
    assert (await client.post(f"{API}/register/options")).status == 401
    assert (await client.post(f"{API}/register/verify")).status == 401


@pytest.mark.parametrize("content", [b"", b"[]", b"no json", b"[" * 100_000])
async def test_malformed_requests_are_answered_politely(
    hass, hass_client, content: bytes
) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()
    await async_register(client, new_key())
    json_type = {"Content-Type": "application/json"}

    async def status(method: str, path: str) -> int:
        response = await client.request(
            method, f"{API}/{path}", data=content, headers=json_type
        )
        return response.status

    assert await status("POST", "login/options") == 200
    assert await status("POST", "register/options") == 200
    assert await status("POST", "register/verify") == 400
    assert await status("PATCH", "credentials") == 404
    assert await status("DELETE", "credentials") == 404


async def test_changed_options_apply_without_a_restart(hass, hass_client) -> None:
    """Views and the sign-in page used to disagree until the next start."""
    entry = await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key()
    await async_register(client, key)

    hass.config_entries.async_update_entry(
        entry, options={**SETTINGS, "require_user_verification": True}
    )
    await hass.async_block_till_done()

    options = await async_login_options(client)
    assert options["publicKey"]["userVerification"] == "required"
    assert await async_can_sign_in(client, key)
    assert not await async_can_sign_in(client, key, flags=1)


async def test_reload_keeps_passkeys_working(hass, hass_client) -> None:
    entry = await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key()
    await async_register(client, key)

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert get_runtime(hass) is None
    assert hass.auth.get_auth_provider(DOMAIN, None) is None
    assert (await client.post(f"{API}/login/options")).status == 404

    assert await hass.config_entries.async_setup(entry.entry_id)
    assert await async_can_sign_in(client, key)


async def test_domain_cannot_change_while_passkeys_protect_a_login(
    hass, hass_client
) -> None:
    """All registered passkeys belong to the old domain and would stop working."""
    entry = await async_setup_passkeys(hass)
    client = await hass_client()
    registered = await async_register(client, new_key())
    user = await hass.auth.async_get_user(registered["user_id"])

    async def change_domain() -> dict:
        form = await hass.config_entries.options.async_init(entry.entry_id)
        return await hass.config_entries.options.async_configure(
            form["flow_id"],
            user_input={
                **SETTINGS,
                "rp_id": "new.example.com",
                "allowed_origins": "https://new.example.com",
            },
        )

    await hass.auth.async_enable_user_mfa(user, DOMAIN, {})
    refused = await change_domain()
    await hass.auth.async_disable_user_mfa(user, DOMAIN)
    accepted = await change_domain()
    await hass.async_block_till_done()

    assert refused["errors"] == {"rp_id": "rp_id_in_use"}
    assert accepted["type"] == "create_entry"
    assert get_runtime(hass).webauthn.rp_id == "new.example.com"
