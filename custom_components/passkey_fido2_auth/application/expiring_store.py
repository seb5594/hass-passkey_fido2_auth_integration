"""Short-lived items that visitors can create before they are signed in."""

from __future__ import annotations

import time
from collections import OrderedDict
from threading import Lock
from typing import Generic, TypeVar

Item = TypeVar("Item")


class ExpiringStore(Generic[Item]):
    """Keeps items for a limited time and within a fixed number.

    When too many are pending, the oldest one is dropped, so a flood of requests
    neither fills the memory nor locks out the next visitor.
    """

    def __init__(self, ttl_seconds: int, max_pending: int) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_pending = max_pending
        # Filled on the event loop, but also emptied in the executor.
        self._lock = Lock()
        # Ordered by creation and therefore also by expiry.
        self._pending: OrderedDict[str, tuple[float, Item]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._pending)

    def add(self, key: str, item: Item) -> None:
        """Remember an item until it expires."""
        now = time.monotonic()
        with self._lock:
            self._drop_expired(now)
            while len(self._pending) >= self._max_pending:
                self._pending.popitem(last=False)
            self._pending[key] = (now + self._ttl_seconds, item)

    def get(self, key: str) -> Item | None:
        """Return a pending item and keep it."""
        with self._lock:
            self._drop_expired(time.monotonic())
            return self._pending.get(key, (0, None))[1]

    def pop(self, key: str) -> Item | None:
        """Hand out a pending item exactly once."""
        with self._lock:
            self._drop_expired(time.monotonic())
            return self._pending.pop(key, (0, None))[1]

    def _drop_expired(self, now: float) -> None:
        while self._pending:
            expires_at, _ = next(iter(self._pending.values()))
            if now <= expires_at:
                return
            self._pending.popitem(last=False)
