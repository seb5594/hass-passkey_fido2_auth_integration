"""Challenges that were sent to a browser and are still unanswered."""

from __future__ import annotations

import secrets

from ..domain import AuthChallenge, PasskeyDomainError
from .expiring_store import ExpiringStore


class ChallengeStore:
    """Issues random challenges that are valid for one answer."""

    def __init__(self, ttl_seconds: int, max_pending: int = 10_000) -> None:
        self._pending: ExpiringStore[AuthChallenge] = ExpiringStore(
            ttl_seconds, max_pending
        )

    def __len__(self) -> int:
        return len(self._pending)

    def issue(
        self, user_id: str | None = None, names_credentials: bool = False
    ) -> AuthChallenge:
        """Create a random challenge and remember it until it expires."""
        challenge = AuthChallenge(
            challenge_id=secrets.token_urlsafe(24),
            challenge_bytes=secrets.token_bytes(32),
            user_id=user_id,
            names_credentials=names_credentials,
        )
        self._pending.add(challenge.challenge_id, challenge)
        return challenge

    def consume(self, challenge_id: str) -> AuthChallenge:
        """Hand out a pending challenge exactly once."""
        challenge = self._pending.pop(challenge_id)
        if challenge is None:
            raise PasskeyDomainError(
                "Challenge not found or expired.", code="challenge_expired"
            )
        return challenge
