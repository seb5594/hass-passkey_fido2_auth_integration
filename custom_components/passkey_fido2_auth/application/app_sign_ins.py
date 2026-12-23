"""Sign-ins of the Companion App that continue in the system browser.

The app shows Home Assistant in a web view without passkeys. It therefore opens the
browser, which asks for the passkey and leaves the signed answer here. The app collects
the answer and finishes its own sign-in with it, exactly as if it had asked itself.

Somebody else could start a sign-in and send the link to a victim. That is why browser
and app have to share a network, and why an administrator has to allow all of this. Only
an app at home may be answered from anywhere, because strangers cannot start one there.
"""

from __future__ import annotations

import hmac
import secrets
from dataclasses import dataclass
from typing import Any

from ..const import CHALLENGE_TTL_SECONDS
from ..domain import PasskeyDomainError
from .expiring_store import ExpiringStore

ANY_NETWORK = "any"


@dataclass
class AppSignIn:
    """One sign-in between the click in the app and the answer from the browser."""

    secret: str  # known to the app only
    network: str  # where the browser has to be
    request: dict[str, Any]  # what the browser asks the authenticator for
    answer: dict[str, str] | None = None


class AppSignIns:
    """Passes the request to the browser and its answer back to the app, once each."""

    def __init__(
        self, ttl_seconds: int = CHALLENGE_TTL_SECONDS, max_pending: int = 1_000
    ) -> None:
        self._pending: ExpiringStore[AppSignIn] = ExpiringStore(
            ttl_seconds, max_pending
        )

    def start(self, network: str, request: dict[str, Any]) -> tuple[str, str]:
        """Remember what the app needs; returns the public ID and its secret."""
        sign_in_id, secret = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        self._pending.add(sign_in_id, AppSignIn(secret, network, request))
        return sign_in_id, secret

    def request_for_browser(
        self, sign_in_id: str, network: str | None
    ) -> dict[str, Any]:
        """Return what the browser has to ask for."""
        return self._find_unanswered(sign_in_id, network).request

    def submit_answer(
        self, sign_in_id: str, network: str | None, answer: dict[str, str]
    ) -> None:
        """Keep the answer of the browser for the app."""
        self._find_unanswered(sign_in_id, network).answer = answer

    def collect_answer(self, sign_in_id: str, secret: str) -> dict[str, str] | None:
        """Hand the answer to the app, or nothing while the browser is still busy."""
        sign_in = self._pending.get(sign_in_id)
        if sign_in is None or not hmac.compare_digest(
            sign_in.secret.encode(), secret.encode("utf-8", "replace")
        ):
            raise _expired()
        if sign_in.answer is not None:
            self._pending.pop(sign_in_id)
        return sign_in.answer

    def _find_unanswered(self, sign_in_id: str, network: str | None) -> AppSignIn:
        sign_in = self._pending.get(sign_in_id)
        if sign_in is None or sign_in.answer is not None:
            raise _expired()
        if sign_in.network not in (ANY_NETWORK, network):
            raise PasskeyDomainError(
                "The app and the browser do not use the same network.",
                code="app_other_network",
            )
        return sign_in


def _expired() -> PasskeyDomainError:
    return PasskeyDomainError(
        "This sign-in expired or was already used.", code="app_sign_in_expired"
    )
