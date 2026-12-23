"""Names shown for passkeys."""

from __future__ import annotations

from typing import Any, Iterable

from .passkey_storage import PasskeyStorage

MAX_LABEL_LENGTH = 80
DEFAULT_LABEL = "Passkey"


def clean_label(text: Any) -> str:
    """Reduce client input to one short line; anything else becomes empty."""
    if not isinstance(text, str):
        return ""
    return " ".join(text.split())[:MAX_LABEL_LENGTH].strip()


def automatic_label(
    storage: PasskeyStorage, taken: Iterable[str], fallback: Any = ""
) -> str:
    """Name a passkey after its provider and number repeated names.

    ``fallback`` is used for unknown providers, usually "Security key" or
    "This device" in the language of the user.
    """
    name = storage.provider or clean_label(fallback) or DEFAULT_LABEL
    used = {label.casefold() for label in taken}
    label, number = name, 1
    while label.casefold() in used:
        number += 1
        label = f"{name} {number}"
    return label
