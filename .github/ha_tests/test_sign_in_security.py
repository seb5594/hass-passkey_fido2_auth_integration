"""Attack the running integration with genuine signatures instead of mocks."""

from __future__ import annotations

from typing import Any, Callable

import pytest
from tests_support.passkey_integration import (
    API,
    async_can_sign_in,
    async_login_options,
    async_register,
    async_setup_passkeys,
    async_submit,
    new_key,
)
from tests_support.software_authenticator import (
    FLAG_USER_PRESENT,
    FLAG_USER_VERIFIED,
    SoftwareAuthenticator,
)

from custom_components.passkey_fido2_auth.runtime import get_runtime

# Every attack gets the key of the victim and the request of the sign-in page.
Attack = Callable[[SoftwareAuthenticator, Any], Any]


def _sign_with_another_key(victim: SoftwareAuthenticator, request: Any) -> Any:
    return new_key().get(request, credential_id=victim.credential_id)


def _use_unregistered_key(victim: SoftwareAuthenticator, request: Any) -> Any:
    return new_key().get(request)


def _sign_on_phishing_page(victim: SoftwareAuthenticator, request: Any) -> Any:
    return victim.get(request, client_data={"origin": "https://phishing.example.net"})


def _sign_for_other_domain(victim: SoftwareAuthenticator, request: Any) -> Any:
    return victim.get(request, rp_id="phishing.example.net")


def _sign_other_challenge(victim: SoftwareAuthenticator, request: Any) -> Any:
    return victim.get({"challenge": "QUFBQUFBQUFBQUFBQUFBQQ"})


def _send_a_registration(victim: SoftwareAuthenticator, request: Any) -> Any:
    return victim.get(request, client_data={"type": "webauthn.create"})


def _claim_a_pin_afterwards(victim: SoftwareAuthenticator, request: Any) -> Any:
    honest = victim.get(request, flags=FLAG_USER_PRESENT)
    forged = victim.get(request, flags=FLAG_USER_PRESENT | FLAG_USER_VERIFIED)
    honest["response"]["authenticatorData"] = forged["response"]["authenticatorData"]
    return honest


def _sign_without_touch(victim: SoftwareAuthenticator, request: Any) -> Any:
    return victim.get(request, flags=0)


def _leave_out_the_signature(victim: SoftwareAuthenticator, request: Any) -> Any:
    return victim.get(request, signature=b"")


def _send_only_the_id(victim: SoftwareAuthenticator, request: Any) -> Any:
    return {"id": victim.credential_id_text}


def _send_a_list(victim: SoftwareAuthenticator, request: Any) -> Any:
    return [victim.credential_id_text]


ATTACKS: list[Attack] = [
    _sign_with_another_key,
    _use_unregistered_key,
    _sign_on_phishing_page,
    _sign_for_other_domain,
    _sign_other_challenge,
    _send_a_registration,
    _claim_a_pin_afterwards,
    _sign_without_touch,
    _leave_out_the_signature,
    _send_only_the_id,
    _send_a_list,
]


@pytest.mark.parametrize("authenticator_mode", ["all", "external_keys"])
async def test_registered_key_signs_in_as_its_owner(
    hass, hass_client, authenticator_mode: str
) -> None:
    """The honest case proves that the attacks fail for the right reason."""
    await async_setup_passkeys(hass, authenticator_mode=authenticator_mode)
    client = await hass_client()
    key = new_key()
    registered = await async_register(client, key)

    assert await async_can_sign_in(client, key)

    stored = get_runtime(hass).repository.get_by_credential_id(key.credential_id_text)
    assert stored.user_id == registered["user_id"]
    assert stored.sign_count == key.sign_count
    assert stored.last_used_at


@pytest.mark.parametrize("attack", ATTACKS, ids=lambda attack: attack.__name__[1:])
async def test_forged_answers_are_refused(hass, hass_client, attack: Attack) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()
    victim = new_key()
    await async_register(client, victim)

    options = await async_login_options(client)
    result = await async_submit(
        client, options["challenge_id"], attack(victim, options["publicKey"])
    )

    assert result["type"] == "form"
    assert result["errors"] == {"base": "invalid_auth"}


async def test_oversized_answer_is_refused(hass, hass_client) -> None:
    """A signature that is correct does not help an answer nobody should parse."""
    await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key()
    await async_register(client, key)

    options = await async_login_options(client)
    answer = {**key.get(options["publicKey"]), "padding": "x" * 100_000}
    result = await async_submit(client, options["challenge_id"], answer)

    assert result["type"] in ("form", "too_large")
    assert await async_can_sign_in(client, key)


async def test_recorded_answer_cannot_be_replayed(hass, hass_client) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key()
    await async_register(client, key)

    options = await async_login_options(client)
    recorded = key.get(options["publicKey"])
    first = await async_submit(client, options["challenge_id"], recorded)
    assert first["type"] == "create_entry"

    fresh = await async_login_options(client)
    for challenge_id in (options["challenge_id"], fresh["challenge_id"]):
        replay = await async_submit(client, challenge_id, recorded)
        assert replay["type"] == "form"


async def test_copied_key_with_an_older_counter_is_refused(hass, hass_client) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key()
    key.sign_count = 10
    await async_register(client, key)

    assert await async_can_sign_in(client, key)
    assert not await async_can_sign_in(client, key, sign_count=4)


async def test_removed_passkey_can_no_longer_sign_in(hass, hass_client) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()
    removed, remaining = new_key(), new_key()
    await async_register(client, removed)
    await async_register(client, remaining)

    response = await client.delete(
        f"{API}/credentials", json={"credential_id": removed.credential_id_text}
    )

    assert response.status == 200
    assert not await async_can_sign_in(client, removed)
    assert await async_can_sign_in(client, remaining)


async def test_required_pin_cannot_be_skipped(hass, hass_client) -> None:
    await async_setup_passkeys(hass, require_user_verification=True)
    client = await hass_client()
    key = new_key()
    await async_register(client, key)

    assert not await async_can_sign_in(client, key, flags=FLAG_USER_PRESENT)
    assert await async_can_sign_in(client, key)


async def test_deactivated_user_cannot_sign_in(hass, hass_client) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key()
    registered = await async_register(client, key)
    await hass.auth.async_create_user("Owner", group_ids=["system-admin"])
    user = await hass.auth.async_get_user(registered["user_id"])

    # Core protects its owner from being deactivated.
    object.__setattr__(user, "is_active", False)
    if hasattr(user, "invalidate_cache"):
        user.invalidate_cache()

    assert not await async_can_sign_in(client, key)


async def test_passkey_of_another_user_cannot_be_overwritten(hass, hass_client) -> None:
    """An authenticator may claim any ID, so a known one must stay untouched."""
    await async_setup_passkeys(hass)
    client = await hass_client()
    victim = new_key()
    registered = await async_register(client, victim)
    repository = get_runtime(hass).repository
    owner = await hass.auth.async_create_user("Real owner")
    repository.get_by_credential_id(victim.credential_id_text).user_id = owner.id

    attacker = new_key()
    attacker.credential_id = victim.credential_id
    response = await client.post(f"{API}/register/options")
    options = await response.json()
    response = await client.post(
        f"{API}/register/verify",
        json={
            "challenge_id": options["challenge_id"],
            "credential": attacker.create(options["publicKey"]),
        },
    )

    assert response.status == 400
    assert (await response.json())["error"] == "already_registered"
    stored = repository.get_by_credential_id(victim.credential_id_text)
    assert stored.user_id == owner.id != registered["user_id"]
    assert not await async_can_sign_in(client, attacker)
