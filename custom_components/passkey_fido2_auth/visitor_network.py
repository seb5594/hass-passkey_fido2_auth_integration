"""Which network a visitor comes from, judged by the address Home Assistant sees."""

from __future__ import annotations

from ipaddress import IPv4Address, IPv6Address, IPv6Network, ip_address
from typing import TYPE_CHECKING

from homeassistant.util.network import is_local

from .application.app_sign_ins import ANY_NETWORK
from .domain import PasskeyDomainError

if TYPE_CHECKING:
    from aiohttp import web


def _address_of(request: web.Request) -> IPv4Address | IPv6Address | None:
    """Return the address of the visitor, if Home Assistant sees it."""
    # Core before 0.115 keeps the address behind a proxy in a field of its own.
    remote = str(request.get("ha_real_ip") or request.remote or "")
    try:
        address = ip_address(remote.partition("%")[0])
    except ValueError:
        return None
    address = getattr(address, "ipv4_mapped", None) or address
    # Everybody comes from here if a local proxy or tunnel hides its visitors.
    return None if address.is_loopback else address


def network_of(request: web.Request) -> str | None:
    """Return what the app and the browser on one device have in common.

    Both reach Home Assistant through the same connection. With IPv6, programs may
    use different addresses, but they share the network part.
    """
    address = _address_of(request)
    if isinstance(address, IPv6Address):
        return str(IPv6Network((str(address), 64), strict=False))
    return str(address) if address else None


def network_for_answer(request: web.Request) -> str:
    """Return where the browser has to be to answer for this app.

    At home, the app often uses a local address, but passkeys need the public one. The
    browser then takes another way to Home Assistant than the app.
    """
    address = _address_of(request)
    if address is None:
        raise PasskeyDomainError(
            "Home Assistant does not see the address of this visitor.",
            code="app_network_unknown",
        )
    return ANY_NETWORK if is_local(address) else str(network_of(request))
