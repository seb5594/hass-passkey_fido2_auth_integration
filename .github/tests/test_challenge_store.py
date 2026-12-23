"""Challenges have to be random, short-lived, and valid exactly once."""

from __future__ import annotations

from time import perf_counter

import pytest
from tests_support.performance_reporting import report_performance_metric

from custom_components.passkey_fido2_auth.application.challenge_store import (
    ChallengeStore,
)
from custom_components.passkey_fido2_auth.domain import PasskeyDomainError


def test_challenge_can_be_used_only_once() -> None:
    store = ChallengeStore(ttl_seconds=60)
    issued = store.issue(user_id="user-1")

    assert store.consume(issued.challenge_id) == issued
    with pytest.raises(PasskeyDomainError) as refusal:
        store.consume(issued.challenge_id)
    assert refusal.value.code == "challenge_expired"


def test_expired_challenges_are_refused_and_forgotten() -> None:
    store = ChallengeStore(ttl_seconds=-1)
    issued = store.issue()

    with pytest.raises(PasskeyDomainError):
        store.consume(issued.challenge_id)
    assert len(store) == 0


def test_challenges_are_random() -> None:
    store = ChallengeStore(ttl_seconds=60)
    first, second = store.issue(), store.issue()

    assert len(first.challenge_bytes) == 32
    assert first.challenge_bytes != second.challenge_bytes
    assert first.challenge_id != second.challenge_id


def test_flood_neither_fills_the_memory_nor_locks_anybody_out() -> None:
    store = ChallengeStore(ttl_seconds=60, max_pending=3)
    flood = [store.issue() for _ in range(50)]
    honest = store.issue()

    assert len(store) == 3
    assert store.consume(honest.challenge_id) == honest
    with pytest.raises(PasskeyDomainError):
        store.consume(flood[0].challenge_id)


def test_issuing_stays_fast_while_many_are_pending(capsys) -> None:
    """Every visitor of the sign-in page asks for one on the event loop."""
    store = ChallengeStore(ttl_seconds=60, max_pending=5_000)
    durations_ms = []
    for _ in range(3):
        started = perf_counter()
        for _ in range(4_000):
            store.issue()
        durations_ms.append((perf_counter() - started) * 1000)

    slowest_ms = max(durations_ms)
    with capsys.disabled():
        report_performance_metric(
            "ChallengeStore burst: 4,000 challenges, 3 runs; "
            f"slowest total={slowest_ms:.2f} ms"
        )
    assert slowest_ms < 200
