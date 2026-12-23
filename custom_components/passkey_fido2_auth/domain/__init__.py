"""Domain layer: passkeys, where they are stored, and the ceremonies around them."""

from .encoding import from_base64url, to_base64url
from .labels import DEFAULT_LABEL, automatic_label, clean_label
from .models import (
    AuthChallenge,
    PasskeyDomainError,
    StoredPasskeyCredential,
    VerifiedRegistration,
    VerifiedSignIn,
)
from .origins import is_domain, is_secure_origin, normalize_domain, split_origins
from .passkey_storage import PasskeyStorage, recognise_storage

__all__ = [
    "DEFAULT_LABEL",
    "AuthChallenge",
    "PasskeyDomainError",
    "PasskeyStorage",
    "StoredPasskeyCredential",
    "VerifiedRegistration",
    "VerifiedSignIn",
    "automatic_label",
    "clean_label",
    "from_base64url",
    "is_domain",
    "is_secure_origin",
    "normalize_domain",
    "recognise_storage",
    "split_origins",
    "to_base64url",
]
