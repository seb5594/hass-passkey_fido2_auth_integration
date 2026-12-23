"""Attack the verification of browser responses with genuine signatures.

These tests need neither Home Assistant nor mocks. They have to pass with every
combination of Python, cryptography, and fido2 that a Core release brings along,
because older fido2 releases check less on their own.
"""

from __future__ import annotations

import json
from time import perf_counter
from typing import Any

import pytest
from tests_support.software_authenticator import (
    EDDSA,
    ES256,
    FLAG_USER_PRESENT,
    FLAG_USER_VERIFIED,
    RS256,
    SoftwareAuthenticator,
    encode_cbor,
    to_base64url,
)

from custom_components.passkey_fido2_auth.application.response_verifier import (
    ResponseVerifier,
)
from custom_components.passkey_fido2_auth.domain import (
    VerifiedRegistration,
    VerifiedSignIn,
)

RP_ID = "ha.example.com"
ORIGIN = "https://ha.example.com"
CHALLENGE = bytes(range(32))
OPTIONS = {"challenge": to_base64url(CHALLENGE)}
YUBIKEY_AAGUID = "2fc0579f-8113-47ea-b116-bb5a8db9202a"

ALGORITHMS = pytest.mark.parametrize(
    "algorithm", [ES256, EDDSA, RS256], ids=["ES256", "EdDSA", "RS256"]
)

# Each entry changes one thing an honest browser or security key would never send.
# The signature still covers it, so only the named check can refuse the response.
FORGED_CONTEXT = {
    "missing type": {"client_data": {"type": None}},
    "unknown type": {"client_data": {"type": "payment.get"}},
    "other challenge": {"client_data": {"challenge": to_base64url(bytes(32))}},
    "shortened challenge": {"client_data": {"challenge": OPTIONS["challenge"][:-4]}},
    "empty challenge": {"client_data": {"challenge": ""}},
    "missing challenge": {"client_data": {"challenge": None}},
    "phishing origin": {"client_data": {"origin": "https://phishing.example.net"}},
    "origin with our name in front": {
        "client_data": {"origin": "https://ha.example.com.phishing.net"}
    },
    "subdomain": {"client_data": {"origin": "https://other.ha.example.com"}},
    "other port": {"client_data": {"origin": "https://ha.example.com:8443"}},
    "unencrypted page": {"client_data": {"origin": "http://ha.example.com"}},
    "opaque origin": {"client_data": {"origin": "null"}},
    "missing origin": {"client_data": {"origin": None}},
    "page inside a frame": {"client_data": {"crossOrigin": True}},
    "page below another site": {
        "client_data": {"topOrigin": "https://phishing.example.net"}
    },
    "passkey of another domain": {"rp_id": "phishing.example.net"},
    "passkey of the parent domain": {"rp_id": "example.com"},
    "no touch": {"flags": 0},
    "PIN without touch": {"flags": FLAG_USER_VERIFIED},
}

FORGED_SIGNATURES = {
    "empty": b"",
    "all zero": bytes(64),
    "both numbers zero": bytes.fromhex("3006020100020100"),
    "both numbers one": bytes.fromhex("3006020101020101"),
    "noise": bytes(range(72)),
}

UNSUPPORTED_ALGORITHMS = {
    "ES384": -35,
    "ES512": -36,
    "PS256": -37,
    "ES256K": -47,
    "RS1": -65535,
    "unknown": -9999,
    "symmetric": 5,
}

CBOR_BOMBS = {
    "empty": b"",
    "missing entries": b"\xa3",
    "huge text": b"\x7b" + b"\xff" * 8,
    "huge bytes": b"\x5b" + b"\x7f" * 8,
    "huge list": b"\x9b" + b"\xff" * 8,
    "huge map": b"\xbb" + b"\xff" * 8,
    "nested lists": b"\x81" * 100_000,
    "nested maps": b"\xa1" * 100_000,
    "nested tags": b"\xc1" * 100_000,
    "endless list": b"\x9f" * 1_000,
    "number": b"\x01",
    "empty map": b"\xa0",
}

MALFORMED = {
    "nothing": {},
    "no parts": {"rawId": "AAAA", "response": {}},
    "null parts": {"rawId": "AAAA", "response": None},
    "list of parts": {"rawId": "AAAA", "response": ["clientDataJSON"]},
    "numbers": {
        "rawId": 1,
        "response": {
            "clientDataJSON": 1,
            "attestationObject": 2,
            "authenticatorData": 3,
            "signature": 4,
        },
    },
}

MALFORMED_CLIENT_DATA = {
    "nothing": b"",
    "no text": b"\xff\xfe\x00",
    "no JSON": b"client data",
    "null": b"null",
    "number": b"1",
    "list": b"[]",
    "nested lists": b"[" * 100_000,
    "nested objects": b'{"a":' * 100_000,
}

refused = pytest.raises(Exception)  # noqa: B017 - the caller maps all of them


def _verifier(require_user_verification: bool = False) -> ResponseVerifier:
    return ResponseVerifier(RP_ID, [ORIGIN], require_user_verification)


def _key(algorithm: int = ES256, **settings: Any) -> SoftwareAuthenticator:
    return SoftwareAuthenticator(RP_ID, ORIGIN, algorithm=algorithm, **settings)


def _register(
    key: SoftwareAuthenticator, verifier: ResponseVerifier | None = None, **forged: Any
) -> VerifiedRegistration:
    response = key.create(OPTIONS, **forged)
    return (verifier or _verifier()).verify_registration(response, CHALLENGE)


def _sign_in(
    registration: VerifiedRegistration,
    response: Any,
    verifier: ResponseVerifier | None = None,
    last_sign_count: int = 0,
) -> VerifiedSignIn:
    return (verifier or _verifier()).verify_sign_in(
        response,
        CHALLENGE,
        credential_id=registration.credential_id,
        public_key=registration.public_key,
        last_sign_count=last_sign_count,
    )


# --- What has to work -----------------------------------------------------------


@ALGORITHMS
def test_registered_key_signs_in(algorithm: int) -> None:
    key = _key(algorithm, aaguid=YUBIKEY_AAGUID)

    registration = _register(key)
    sign_in = _sign_in(registration, key.get(OPTIONS))

    assert registration == VerifiedRegistration(
        credential_id=key.credential_id,
        public_key=registration.public_key,
        sign_count=0,
        aaguid=YUBIKEY_AAGUID,
        synced=False,
    )
    assert sign_in == VerifiedSignIn(sign_count=1, synced=False)


@ALGORITHMS
def test_keys_stored_by_older_releases_still_sign_in(algorithm: int) -> None:
    """They saved the public key exactly as the security key had sent it."""
    key = _key(algorithm)
    stored = VerifiedRegistration(
        key.credential_id, encode_cbor(key.key.cose_key()), 0, key.aaguid, False
    )

    assert _sign_in(stored, key.get(OPTIONS)).sign_count == 1


@ALGORITHMS
def test_stored_public_key_describes_the_same_key(algorithm: int) -> None:
    key = _key(algorithm)

    public_key = _register(key).public_key

    assert sorted(public_key) == sorted(encode_cbor(key.key.cose_key()))


@ALGORITHMS
@pytest.mark.parametrize("attestation", ["none", "packed"])
def test_answers_of_real_security_keys_are_understood(
    algorithm: int, attestation: str
) -> None:
    """Chrome lets keys protect the passkey, which adds data behind the key."""
    key = _key(algorithm)
    registration = _register(
        key, attestation=attestation, extensions={"credProtect": 2}
    )

    assert _sign_in(registration, key.get(OPTIONS, extensions={"credProtect": 2}))


def test_synced_passkeys_never_count() -> None:
    """Password managers copy their passkeys and therefore always send zero."""
    key = _key(synced=True, attachment="platform")
    registration = _register(key)

    sign_in = _sign_in(registration, key.get(OPTIONS, sign_count=0))

    assert registration.synced
    assert sign_in == VerifiedSignIn(sign_count=0, synced=True)


def test_longest_allowed_credential_id_is_accepted() -> None:
    key = _key()
    key.credential_id = bytes(1023)

    assert _sign_in(_register(key), key.get(OPTIONS))


# --- What must never work -------------------------------------------------------


@ALGORITHMS
@pytest.mark.parametrize("forged", FORGED_CONTEXT.values(), ids=FORGED_CONTEXT)
def test_forged_context_is_refused(algorithm: int, forged: dict[str, Any]) -> None:
    key = _key(algorithm)
    registration = _register(key)

    with refused:
        _register(_key(algorithm), **forged)
    with refused:
        _sign_in(registration, key.get(OPTIONS, **forged))


@ALGORITHMS
def test_registration_and_sign_in_are_not_interchangeable(algorithm: int) -> None:
    key = _key(algorithm)
    registration = _register(key)

    with refused:
        _register(_key(algorithm), client_data={"type": "webauthn.get"})
    with refused:
        _sign_in(
            registration, key.get(OPTIONS, client_data={"type": "webauthn.create"})
        )


@ALGORITHMS
@pytest.mark.parametrize("signature", FORGED_SIGNATURES.values(), ids=FORGED_SIGNATURES)
def test_forged_signature_is_refused(algorithm: int, signature: bytes) -> None:
    key = _key(algorithm)
    registration = _register(key)

    with refused:
        _sign_in(registration, key.get(OPTIONS, signature=signature))


@ALGORITHMS
@pytest.mark.parametrize("other", [ES256, EDDSA, RS256])
def test_signature_of_another_key_is_refused(algorithm: int, other: int) -> None:
    victim, attacker = _key(algorithm), _key(other)
    registration = _register(victim)

    with refused:
        _sign_in(
            registration, attacker.get(OPTIONS, credential_id=victim.credential_id)
        )


@ALGORITHMS
def test_changes_after_signing_are_refused(algorithm: int) -> None:
    key = _key(algorithm, user_verified=False)
    registration = _register(key)
    client_data = key.client_data("webauthn.get", OPTIONS, {})
    honest = key.get(OPTIONS, sign_count=1)

    def changed(name: str, value: bytes) -> dict[str, Any]:
        return {**honest, "response": {**honest["response"], name: to_base64url(value)}}

    signature = key.sign(key.auth_data({"sign_count": 1}), client_data)
    pretends_pin = key.auth_data(
        {"sign_count": 1, "flags": FLAG_USER_PRESENT | FLAG_USER_VERIFIED}
    )
    assert _sign_in(registration, changed("signature", signature))
    for name, value in (
        ("authenticatorData", pretends_pin),
        ("authenticatorData", key.auth_data({"sign_count": 9})),
        ("authenticatorData", key.auth_data({"sign_count": 1}) + b"\x00"),
        ("authenticatorData", key.auth_data({"sign_count": 1})[:-1]),
        ("authenticatorData", b""),
        ("clientDataJSON", client_data + b" "),
        ("signature", signature[:-1]),
        ("signature", signature[:-1] + bytes([signature[-1] ^ 1])),
    ):
        with refused:
            _sign_in(registration, changed(name, value))


@ALGORITHMS
def test_response_has_to_name_the_stored_passkey(algorithm: int) -> None:
    key = _key(algorithm)
    registration = _register(key)

    with refused:
        _sign_in(registration, key.get(OPTIONS, credential_id=bytes(32)))
    with refused:
        _sign_in(registration, key.get(OPTIONS, credential_id=b""))


@ALGORITHMS
@pytest.mark.parametrize("last, reported", [(1, 1), (10, 4), (10, 0), (2**32 - 1, 0)])
def test_copied_key_is_refused(algorithm: int, last: int, reported: int) -> None:
    """A counter that stands still or goes back means that a copy exists."""
    key = _key(algorithm)
    registration = _register(key)

    with refused:
        _sign_in(
            registration, key.get(OPTIONS, sign_count=reported), last_sign_count=last
        )


@ALGORITHMS
def test_required_user_verification_is_enforced(algorithm: int) -> None:
    strict = _verifier(require_user_verification=True)
    key = _key(algorithm)
    registration = _register(key, strict)

    assert _sign_in(registration, key.get(OPTIONS), strict)
    with refused:
        _register(_key(algorithm, user_verified=False), strict)
    with refused:
        _sign_in(registration, key.get(OPTIONS, flags=FLAG_USER_PRESENT), strict)


@pytest.mark.parametrize(
    "algorithm", UNSUPPORTED_ALGORITHMS.values(), ids=UNSUPPORTED_ALGORITHMS
)
def test_only_offered_algorithms_can_be_registered(algorithm: int) -> None:
    """Some of them are broken, and older fido2 releases accept them all."""
    key = _key()

    with refused:
        _register(key, cose_key={**key.key.cose_key(), 3: algorithm})


@ALGORITHMS
def test_unusable_public_key_is_not_registered(algorithm: int) -> None:
    key = _key(algorithm)
    good = key.key.cose_key()
    for broken in (
        {name: value for name, value in good.items() if name != -2},
        {**good, -2: b""},
        {**good, -2: bytes(31), -3: bytes(31)},
        {**good, -1: 2},
        {3: algorithm},
        {},
    ):
        with refused:
            _register(key, cose_key=broken)


@pytest.mark.parametrize("length", [0, 1024, 5000])
def test_credential_id_length_is_limited(length: int) -> None:
    with refused:
        _register(_key(), credential_id=bytes(length))


def test_registration_needs_a_new_passkey() -> None:
    """Data of a sign-in has the right format but contains no key."""
    key = _key()

    with refused:
        _register(key, auth_data=key.auth_data({}))
    with refused:
        _register(key, auth_data=key.auth_data({}, credential=True)[:-10])
    with refused:
        _register(key, auth_data=key.auth_data({}, credential=True) + b"\x00")


@pytest.mark.parametrize("content", CBOR_BOMBS.values(), ids=CBOR_BOMBS)
def test_malicious_cbor_is_refused_quickly(content: bytes) -> None:
    key = _key()
    header = key.auth_data({}, credential=True)[: 37 + 16 + 2 + 32]
    started = perf_counter()

    with refused:
        _register(key, attestation_object=content)
    with refused:
        _register(key, auth_data=header + content)

    assert perf_counter() - started < 5


@pytest.mark.parametrize("response", MALFORMED.values(), ids=MALFORMED)
def test_malformed_response_is_refused(response: Any) -> None:
    registration = _register(_key())

    with refused:
        _verifier().verify_registration(response, CHALLENGE)
    with refused:
        _sign_in(registration, response)


@pytest.mark.parametrize(
    "content", MALFORMED_CLIENT_DATA.values(), ids=MALFORMED_CLIENT_DATA
)
def test_malformed_client_data_is_refused(content: bytes) -> None:
    key = _key()
    registration = _register(key)

    for response in (key.create(OPTIONS), key.get(OPTIONS)):
        response["response"]["clientDataJSON"] = to_base64url(content)
        with refused:
            _verifier().verify_registration(response, CHALLENGE)
        with refused:
            _sign_in(registration, response)


def test_repeated_fields_do_not_confuse_the_checks() -> None:
    """Two parsers must never read different values from the same client data."""
    key = _key()
    registration = _register(key)
    honest = json.dumps(
        {"type": "webauthn.get", "challenge": OPTIONS["challenge"], "origin": ORIGIN}
    )
    for hidden in ('"crossOrigin":true', '"origin":"https://phishing.example.net"'):
        client_data = (honest[:-1] + "," + hidden + "}").encode()
        auth_data = key.auth_data({"sign_count": 1})
        response = key.get(OPTIONS)
        response["response"] = {
            "clientDataJSON": to_base64url(client_data),
            "authenticatorData": to_base64url(auth_data),
            "signature": to_base64url(key.sign(auth_data, client_data)),
        }
        with refused:
            _sign_in(registration, response)
