"""Sign-ins of the app wait for the browser: briefly, once, and in the same network."""

from __future__ import annotations

import pytest

from custom_components.passkey_fido2_auth.application import AppSignIns
from custom_components.passkey_fido2_auth.application.app_sign_ins import ANY_NETWORK
from custom_components.passkey_fido2_auth.domain import PasskeyDomainError

HOME = "203.0.113.7"
REQUEST = {"challenge_id": "challenge-1", "publicKey": {"challenge": "AQID"}}
ANSWER = {"challenge_id": "challenge-1", "assertion": "{}"}


def test_answer_reaches_the_app_exactly_once() -> None:
    sign_ins = AppSignIns()
    sign_in_id, secret = sign_ins.start(HOME, REQUEST)

    assert sign_ins.request_for_browser(sign_in_id, HOME) == REQUEST
    assert sign_ins.collect_answer(sign_in_id, secret) is None
    sign_ins.submit_answer(sign_in_id, HOME, ANSWER)
    assert sign_ins.collect_answer(sign_in_id, secret) == ANSWER

    with pytest.raises(PasskeyDomainError) as refusal:
        sign_ins.collect_answer(sign_in_id, secret)
    assert refusal.value.code == "app_sign_in_expired"


@pytest.mark.parametrize("secret", ["", "wrong", "sécret"])
def test_answer_needs_the_secret_of_the_app(secret: str) -> None:
    sign_ins = AppSignIns()
    sign_in_id, right_secret = sign_ins.start(HOME, REQUEST)
    sign_ins.submit_answer(sign_in_id, HOME, ANSWER)

    with pytest.raises(PasskeyDomainError):
        sign_ins.collect_answer(sign_in_id, secret)
    assert sign_ins.collect_answer(sign_in_id, right_secret) == ANSWER


@pytest.mark.parametrize("network", [HOME, "198.51.100.9", None])
def test_app_at_home_accepts_an_answer_from_anywhere(network: str | None) -> None:
    sign_ins = AppSignIns()
    sign_in_id, secret = sign_ins.start(ANY_NETWORK, REQUEST)

    assert sign_ins.request_for_browser(sign_in_id, network) == REQUEST
    sign_ins.submit_answer(sign_in_id, network, ANSWER)

    assert sign_ins.collect_answer(sign_in_id, secret) == ANSWER


def test_other_networks_can_neither_read_nor_answer() -> None:
    sign_ins = AppSignIns()
    sign_in_id, secret = sign_ins.start(HOME, REQUEST)

    for attempt in (
        lambda: sign_ins.request_for_browser(sign_in_id, "198.51.100.9"),
        lambda: sign_ins.submit_answer(sign_in_id, "198.51.100.9", ANSWER),
    ):
        with pytest.raises(PasskeyDomainError) as refusal:
            attempt()
        assert refusal.value.code == "app_other_network"
    assert sign_ins.collect_answer(sign_in_id, secret) is None


def test_first_answer_cannot_be_replaced() -> None:
    sign_ins = AppSignIns()
    sign_in_id, secret = sign_ins.start(HOME, REQUEST)
    sign_ins.submit_answer(sign_in_id, HOME, ANSWER)

    with pytest.raises(PasskeyDomainError):
        sign_ins.submit_answer(sign_in_id, HOME, {**ANSWER, "assertion": "other"})
    assert sign_ins.collect_answer(sign_in_id, secret) == ANSWER


def test_expired_sign_ins_are_forgotten() -> None:
    sign_ins = AppSignIns(ttl_seconds=-1)
    sign_in_id, secret = sign_ins.start(HOME, REQUEST)

    with pytest.raises(PasskeyDomainError):
        sign_ins.request_for_browser(sign_in_id, HOME)
    with pytest.raises(PasskeyDomainError):
        sign_ins.collect_answer(sign_in_id, secret)


def test_flood_does_not_lock_out_the_next_visitor() -> None:
    sign_ins = AppSignIns(max_pending=3)
    flood = [sign_ins.start(HOME, REQUEST) for _ in range(50)]
    honest, _ = sign_ins.start(HOME, REQUEST)

    assert sign_ins.request_for_browser(honest, HOME) == REQUEST
    with pytest.raises(PasskeyDomainError):
        sign_ins.request_for_browser(flood[0][0], HOME)
