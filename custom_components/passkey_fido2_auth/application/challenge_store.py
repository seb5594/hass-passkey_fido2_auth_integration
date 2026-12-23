"""Challenges that were sent to a browser and are still unanswered."""

from __future__ import annotations

import secrets
import time
from collections import OrderedDict
from threading import Lock

from ..domain import AuthChallenge, PasskeyDomainError


class ChallengeStore:
    """Issues single-use challenges within a fixed amount of memory.

    Anybody can request sign-in challenges. When too many are pending, the oldest
    one is dropped, so a flood of requests cannot lock out the next visitor.
    """

    def __init__(self, ttl_seconds: int, max_pending: int = 10_000) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_pending = max_pending
        # Issued on the event loop, consumed in the executor.
        self._lock = Lock()
        # Ordered by issue time and therefore also by expiry.
        self._pending: OrderedDict[str, AuthChallenge] = OrderedDict()

    def __len__(self) -> int:
        return len(self._pending)

    def issue(
        self, user_id: str | None = None, names_credentials: bool = False
    ) -> AuthChallenge:
        """Create a random challenge and remember it until it expires."""
        now = time.monotonic()
        challenge = AuthChallenge(
            challenge_id=secrets.token_urlsafe(24),
            challenge_bytes=secrets.token_bytes(32),
            expires_at_monotonic=now + self._ttl_seconds,
            user_id=user_id,
            names_credentials=names_credentials,
        )
        with self._lock:
            self._drop_expired(now)
            while len(self._pending) >= self._max_pending:
                self._pending.popitem(last=False)
            self._pending[challenge.challenge_id] = challenge
        return challenge

    def consume(self, challenge_id: str) -> AuthChallenge:
        """Hand out a pending challenge exactly once."""
        with self._lock:
            self._drop_expired(time.monotonic())
            challenge = self._pending.pop(challenge_id, None)
        if challenge is None:
            raise PasskeyDomainError(
                "Challenge not found or expired.", code="challenge_expired"
            )
        return challenge

    def _drop_expired(self, now: float) -> None:
        while self._pending:
            oldest = next(iter(self._pending.values()))
            if now <= oldest.expires_at_monotonic:
                return
            self._pending.popitem(last=False)
