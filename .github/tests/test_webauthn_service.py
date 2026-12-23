"""Registration and sign-in as the browser sees them, with genuine signatures."""

from __future__ import annotations

from typing import Any

import pytest
from tests_support.software_authenticator import SoftwareAuthenticator

from custom_components.passkey_fido2_auth.application import WebAuthnService
from custom_components.passkey_fido2_auth.domain import (
    PasskeyDomainError,
    StoredPasskeyCredential,
)

RP_ID = "ha.example.com"
ORIGIN = "https://ha.example.com"


def _service(**settings: Any) -> WebAuthnService:
    return WebAuthnService(
        rp_id=RP_ID, rp_name="Home Assistant", allowed_origins=[ORIGIN], **settings
    )


def _register(
    service: WebAuthnService, key: SoftwareAuthenticator, user_id: str = "user-1"
) -> StoredPasskeyCredential:
    challenge_id, options = service.begin_registration(user_id, "Anna", [])
    return service.complete_registration(
        challenge_id, user_id, "Anna", key.create(options)
    )


def _stored(transports: tuple[str, ...] = ("usb", "nfc")) -> StoredPasskeyCredential:
    return StoredPasskeyCredential(
        credential_id="eXViaWtleQ",
        public_key="a2V5",
        user_id="user-1",
        username="Anna",
        label="YubiKey",
        transports=list(transports),
    )


# --- Requests -------------------------------------------------------------------


def test_registration_asks_for_a_passkey_every_provider_can_show() -> None:
    """Only discoverable passkeys appear in password managers and key apps."""
    _, options = _service().begin_registration("user-1", "Anna", [])

    assert options["rp"] == {"id": RP_ID, "name": "Home Assistant"}
    assert options["user"]["name"] == "Anna"
    assert options["authenticatorSelection"] == {
        "residentKey": "required",
        "requireResidentKey": True,
        "userVerification": "preferred",
    }
    assert options["extensions"] == {"credProps": True}
    assert options["attestation"] == "none"
    assert "hints" not in options


def test_requests_stay_within_what_ctap_2_0_keys_understand() -> None:
    """ES256 is mandatory for every key, RS256 is what Windows Hello brings."""
    _, options = _service().begin_registration("user-1", "Anna", [])

    offered = [item["alg"] for item in options["pubKeyCredParams"]]
    assert offered[0] == -7
    assert -257 in offered


def test_security_key_can_be_requested_explicitly() -> None:
    """This keeps the password manager of the device out of the way."""
    _, options = _service().begin_registration(
        "user-1", "Anna", [], security_key=True
    )

    selection = options["authenticatorSelection"]
    assert selection["authenticatorAttachment"] == "cross-platform"
    assert selection["residentKey"] == "required"
    assert options["hints"] == ["security-key"]
    assert options["attestation"] == "direct"


def test_keys_without_storage_need_external_key_mode() -> None:
    """Otherwise the sign-in page could never find the passkey again."""
    _, regular = _service().begin_registration("user-1", "Anna", [], discoverable=False)
    _, external = _service(authenticator_mode="external_keys").begin_registration(
        "user-1", "Anna", [], discoverable=False
    )

    assert regular["authenticatorSelection"]["residentKey"] == "required"
    assert external["authenticatorSelection"]["residentKey"] == "discouraged"
    assert external["authenticatorSelection"]["requireResidentKey"] is False


def test_registered_passkeys_are_excluded_without_transports() -> None:
    """Transports would steer the browser away from password managers."""
    stored = _stored()
    _, options = _service().begin_registration("user-1", "Anna", [stored])

    assert options["excludeCredentials"] == [
        {"type": "public-key", "id": stored.credential_id}
    ]


def test_sign_in_never_lists_passkeys_by_default() -> None:
    """Everybody may open the sign-in page, so it must not reveal any IDs."""
    _, options = _service().begin_authentication([_stored()])

    assert options["rpId"] == RP_ID
    assert options["userVerification"] == "preferred"
    assert "allowCredentials" not in options
    assert "hints" not in options


def test_external_key_mode_lists_passkeys_of_a_named_account_only() -> None:
    service = _service(authenticator_mode="external_keys")

    _, anonymous = service.begin_authentication()
    _, named = service.begin_authentication([_stored()])

    assert anonymous["hints"] == named["hints"] == ["security-key"]
    assert "allowCredentials" not in anonymous
    assert named["allowCredentials"] == [{"type": "public-key", "id": "eXViaWtleQ"}]


def test_required_user_verification_reaches_the_browser() -> None:
    service = _service(require_user_verification=True)

    _, registration = service.begin_registration("user-1", "Anna", [])
    _, sign_in = service.begin_authentication()

    assert registration["authenticatorSelection"]["userVerification"] == "required"
    assert sign_in["userVerification"] == "required"


# --- Answers --------------------------------------------------------------------


def test_registration_remembers_where_the_passkey_is() -> None:
    bitwarden = SoftwareAuthenticator(
        RP_ID,
        ORIGIN,
        aaguid="d548826e-79b4-db40-a3d8-11116f7e8349",
        synced=True,
        attachment="platform",
        transports=("internal", "hybrid"),
    )

    credential = _register(_service(), bitwarden)

    assert credential.storage == ("password_manager", "Bitwarden")
    assert credential.synced is True
    assert credential.discoverable is True
    assert credential.user_id == "user-1"


def test_registered_passkey_signs_in() -> None:
    service, key = _service(), SoftwareAuthenticator(RP_ID, ORIGIN)
    credential = _register(service, key)

    challenge_id, options = service.begin_authentication()
    sign_in = service.complete_authentication(
        challenge_id, key.get(options), credential
    )

    assert sign_in.sign_count == 1
    assert sign_in.discoverable is True


def test_answers_cannot_be_sent_twice() -> None:
    service, key = _service(), SoftwareAuthenticator(RP_ID, ORIGIN)
    credential = _register(service, key)
    challenge_id, options = service.begin_authentication()
    answer = key.get(options)
    service.complete_authentication(challenge_id, answer, credential)

    with pytest.raises(PasskeyDomainError) as refusal:
        service.complete_authentication(challenge_id, answer, credential)

    assert refusal.value.code == "challenge_expired"


def test_refused_answers_use_up_the_challenge_too() -> None:
    service, key = _service(), SoftwareAuthenticator(RP_ID, ORIGIN)
    credential = _register(service, key)
    challenge_id, options = service.begin_authentication()

    with pytest.raises(PasskeyDomainError):
        service.complete_authentication(
            challenge_id, key.get(options, signature=b"wrong"), credential
        )
    with pytest.raises(PasskeyDomainError) as refusal:
        service.complete_authentication(challenge_id, key.get(options), credential)

    assert refusal.value.code == "challenge_expired"


def test_registration_cannot_be_finished_by_another_user() -> None:
    service, key = _service(), SoftwareAuthenticator(RP_ID, ORIGIN)
    challenge_id, options = service.begin_registration("user-1", "Anna", [])

    with pytest.raises(PasskeyDomainError, match="another user"):
        service.complete_registration(challenge_id, "user-2", "Ben", key.create(options))


def test_challenges_belong_to_one_kind_of_ceremony() -> None:
    service, key = _service(), SoftwareAuthenticator(RP_ID, ORIGIN)
    credential = _register(service, key)
    registration_id, registration = service.begin_registration("user-1", "Anna", [])
    sign_in_id, sign_in = service.begin_authentication()

    with pytest.raises(PasskeyDomainError):
        service.complete_authentication(registration_id, key.get(registration), credential)
    with pytest.raises(PasskeyDomainError):
        service.complete_registration(sign_in_id, "user-1", "Anna", key.create(sign_in))


def test_external_key_mode_refuses_everything_else() -> None:
    service = _service(authenticator_mode="external_keys")
    manager = SoftwareAuthenticator(RP_ID, ORIGIN, attachment="platform")
    credential = _register(_service(), manager)

    with pytest.raises(PasskeyDomainError) as registration:
        _register(service, manager)
    challenge_id, options = service.begin_authentication()
    with pytest.raises(PasskeyDomainError) as sign_in:
        service.complete_authentication(challenge_id, manager.get(options), credential)

    assert registration.value.code == "external_key_required"
    assert sign_in.value.code == "external_key_required"


def test_named_passkeys_say_nothing_about_being_discoverable() -> None:
    service = _service(authenticator_mode="external_keys")
    key = SoftwareAuthenticator(RP_ID, ORIGIN)
    challenge_id, options = service.begin_registration(
        "user-1", "Anna", [], discoverable=False
    )
    credential = service.complete_registration(
        challenge_id, "user-1", "Anna", key.create(options)
    )
    challenge_id, options = service.begin_authentication([credential])
    sign_in = service.complete_authentication(
        challenge_id, key.get(options), credential
    )

    assert credential.discoverable is False
    assert sign_in.discoverable is None


@pytest.mark.parametrize(
    "reported",
    [
        {"clientExtensionResults": None, "authenticatorAttachment": 5},
        {"clientExtensionResults": {"credProps": "yes"}},
        {"clientExtensionResults": {"credProps": {"rk": "true"}}},
        {"clientExtensionResults": []},
    ],
)
def test_strange_browser_reports_do_not_break_a_registration(
    reported: dict[str, Any],
) -> None:
    """Browsers without the newer fields are fine; nonsense is treated alike."""
    service, key = _service(), SoftwareAuthenticator(RP_ID, ORIGIN)
    challenge_id, options = service.begin_registration("user-1", "Anna", [])
    answer = {**key.create(options), **reported}
    answer["response"]["transports"] = {"usb": True}

    credential = service.complete_registration(challenge_id, "user-1", "Anna", answer)

    assert credential.discoverable is None
    assert credential.transports == []
