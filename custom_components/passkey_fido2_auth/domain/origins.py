"""Web origins and domain names, written the way browsers report them."""

from __future__ import annotations

from ipaddress import ip_address
from urllib.parse import urlsplit

_DEFAULT_PORTS = {"https": 443, "http": 80}


def normalize_domain(domain: str) -> str:
    """Return a domain in lower case and with encoded special characters."""
    domain = domain.strip().lower()
    try:
        return domain.encode("idna").decode("ascii")
    except UnicodeError:
        return domain


def is_domain(text: str) -> bool:
    """Whether passkeys can be bound to this name. IP addresses are not allowed."""
    if not text or any(character in text for character in " /:@?#"):
        return False
    try:
        ip_address(text)
    except ValueError:
        return True
    return False


def normalize_origin(origin: str) -> str:
    """Drop what browsers leave out: paths, default ports, and capital letters."""
    origin = origin.strip()
    try:
        parts = urlsplit(origin)
        host, port = parts.hostname, parts.port
    except ValueError:
        return origin
    if not host:
        return origin
    host = f"[{host}]" if ":" in host else normalize_domain(host)
    suffix = "" if port in (None, _DEFAULT_PORTS.get(parts.scheme)) else f":{port}"
    return f"{parts.scheme}://{host}{suffix}"


def split_origins(text: str) -> list[str]:
    """Read a comma-separated list of origins."""
    return [normalize_origin(item) for item in text.split(",") if item.strip()]


def is_secure_origin(origin: str) -> bool:
    """Whether browsers offer passkeys on pages of this origin."""
    try:
        parts = urlsplit(origin)
        host, _ = parts.hostname, parts.port
    except ValueError:
        return False
    if parts.scheme == "https":
        return bool(host)
    return parts.scheme == "http" and host == "localhost"
