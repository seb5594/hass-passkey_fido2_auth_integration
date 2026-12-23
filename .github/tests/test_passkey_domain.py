"""Recognising, naming, and storing passkeys."""

from __future__ import annotations

import re

import pytest

from custom_components.passkey_fido2_auth.domain import (
    PasskeyStorage,
    StoredPasskeyCredential,
    VerifiedSignIn,
    automatic_label,
    clean_label,
    is_domain,
    is_secure_origin,
    normalize_domain,
    recognise_storage,
    split_origins,
)
from custom_components.passkey_fido2_auth.domain import passkey_storage

BITWARDEN = "d548826e-79b4-db40-a3d8-11116f7e8349"
YUBIKEY = "2fc0579f-8113-47ea-b116-bb5a8db9202a"
ANONYMOUS = "00000000-0000-0000-0000-000000000000"


@pytest.mark.parametrize(
    "aaguid, transports, attachment, expected",
    [
        (BITWARDEN, ["internal", "hybrid"], "platform", ("password_manager", "Bitwarden")),
        (BITWARDEN.upper(), [], "", ("password_manager", "Bitwarden")),
        (ANONYMOUS, ["usb", "nfc"], "cross-platform", ("security_key", None)),
        (ANONYMOUS, ["internal"], "platform", ("device", None)),
        (ANONYMOUS, ["hybrid"], "cross-platform", ("phone", None)),
        (ANONYMOUS, [], "platform", ("device", None)),
        ("", [], "", ("unknown", None)),
    ],
)
def test_storage_is_recognised(aaguid, transports, attachment, expected) -> None:
    assert recognise_storage(aaguid, transports, attachment) == expected


def test_yubikey_is_recognised() -> None:
    storage = recognise_storage(YUBIKEY)

    assert storage.kind == "security_key"
    assert storage.provider.startswith("YubiKey")


def test_provider_table_is_consistent() -> None:
    listed = [
        aaguid
        for providers in passkey_storage._PROVIDERS.values()
        for aaguids in providers.values()
        for aaguid in aaguids
    ]

    assert len(listed) == len(set(listed)) > 100
    assert ANONYMOUS not in listed
    for aaguid in listed:
        assert re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", aaguid)


def test_automatic_names_are_numbered() -> None:
    bitwarden = PasskeyStorage("password_manager", "Bitwarden")

    assert automatic_label(bitwarden, []) == "Bitwarden"
    assert automatic_label(bitwarden, ["bitwarden"]) == "Bitwarden 2"
    assert automatic_label(bitwarden, ["Bitwarden", "Bitwarden 2"]) == "Bitwarden 3"


def test_unknown_providers_get_a_translated_name() -> None:
    unknown = PasskeyStorage("security_key")

    assert automatic_label(unknown, [], "Sicherheitsschlüssel") == "Sicherheitsschlüssel"
    assert automatic_label(unknown, [], None) == "Passkey"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("  My \n YubiKey\t5 ", "My YubiKey 5"),
        ("x" * 500, "x" * 80),
        ("   ", ""),
        (None, ""),
        ({"label": "x"}, ""),
    ],
)
def test_typed_names_become_one_short_line(text, expected) -> None:
    assert clean_label(text) == expected


def _stored(**fields) -> StoredPasskeyCredential:
    return StoredPasskeyCredential(
        **{
            "credential_id": "aWQ",
            "public_key": "a2V5",
            "user_id": "user-1",
            "username": "Anna",
            "label": "Bitwarden",
            "aaguid": BITWARDEN,
            **fields,
        }
    )


def test_stored_passkey_survives_a_round_trip() -> None:
    credential = _stored(transports=["internal"], discoverable=True, synced=True)

    assert StoredPasskeyCredential.from_dict(credential.to_dict()) == credential


def test_data_of_other_releases_can_be_read() -> None:
    """Older releases stored fewer fields, newer ones may store more."""
    old = {
        "credential_id": "aWQ",
        "public_key": "a2V5",
        "user_id": "user-1",
        "username": "Anna",
        "label": "Office",
        "sign_count": 4,
        "transports": ["usb"],
        "aaguid": YUBIKEY,
        "created_at": "2026-12-01T10:00:00+00:00",
        "last_used_at": None,
    }

    credential = StoredPasskeyCredential.from_dict({**old, "future_field": 1})

    assert credential.label == "Office"
    assert credential.sign_count == 4
    assert credential.discoverable is None
    assert credential.synced is None


def test_public_details_contain_no_key_but_the_provider() -> None:
    details = _stored().to_public_dict()

    assert "public_key" not in details
    assert (details["provider"], details["storage"]) == ("Bitwarden", "password_manager")


def test_sign_in_completes_what_is_known_about_a_passkey() -> None:
    credential = _stored()

    credential.record_use(VerifiedSignIn(sign_count=7, synced=True, discoverable=True))
    credential.record_use(VerifiedSignIn(sign_count=8, synced=True, discoverable=None))

    assert credential.sign_count == 8
    assert credential.synced is True
    assert credential.discoverable is True
    assert credential.last_used_at


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("https://HA.Example.com/lovelace/0", ["https://ha.example.com"]),
        ("https://ha.example.com:443", ["https://ha.example.com"]),
        ("https://ha.example.com:8443/", ["https://ha.example.com:8443"]),
        (" https://a.org , ,https://b.org ", ["https://a.org", "https://b.org"]),
        ("https://müller.example", ["https://xn--mller-kva.example"]),
        ("", []),
    ],
)
def test_typed_addresses_become_browser_origins(typed, expected) -> None:
    assert split_origins(typed) == expected


@pytest.mark.parametrize(
    "origin, secure",
    [
        ("https://ha.example.com", True),
        ("http://localhost:8123", True),
        ("http://ha.example.com", False),
        ("http://localhost.example.com", False),
        ("https://ha.example.com:port", False),
        ("ha.example.com", False),
        ("null", False),
        ("https://", False),
    ],
)
def test_only_origins_with_passkey_support_are_secure(origin, secure) -> None:
    assert is_secure_origin(origin) is secure


@pytest.mark.parametrize(
    "name, valid",
    [
        ("ha.example.com", True),
        ("localhost", True),
        ("192.168.1.10", False),
        ("fd00::1", False),
        ("https://ha.example.com", False),
        ("ha.example.com:8123", False),
        ("ha.example.com/path", False),
        ("", False),
    ],
)
def test_passkeys_need_a_domain(name, valid) -> None:
    assert is_domain(name) is valid


def test_domains_are_written_like_browsers_do() -> None:
    assert normalize_domain(" Müller.Example ") == "xn--mller-kva.example"
