"""Set up the integration and use it the way its web pages do."""

from __future__ import annotations

import json
from typing import Any

from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.passkey_fido2_auth.const import DOMAIN

from .software_authenticator import SoftwareAuthenticator

API = "/api/passkey_fido2_auth"
RP_ID = "ha.example.com"
ORIGIN = "https://ha.example.com"
SETTINGS = {
    "rp_id": RP_ID,
    "rp_name": "Home Assistant",
    "allowed_origins": ORIGIN,
    "require_user_verification": False,
    "authenticator_mode": "all",
    "allow_app_sign_in": False,
}


def new_key(**settings: Any) -> SoftwareAuthenticator:
    """Return a security key that visits the configured address."""
    return SoftwareAuthenticator(RP_ID, ORIGIN, **settings)


def _forget_component(hass: Any, component: str) -> None:
    """Undo the marker that makes the test harness skip a real setup."""
    components = hass.config.components
    # Core's own set type overrides discard() in some releases.
    for name in ("_all_components", "_top_level_components"):
        tracked = getattr(components, name, None)
        if isinstance(tracked, set):
            set.discard(tracked, component)
    if isinstance(components, set):
        set.discard(components, component)
    else:
        components.discard(component)


async def async_setup_web_and_auth(
    hass: Any, http: dict[str, Any] | None = None
) -> None:
    """Start only what the integration needs.

    The whole frontend would also start onboarding, analytics, and more.
    """
    for component in ("http", "auth"):
        _forget_component(hass, component)
        assert await async_setup_component(hass, component, {"http": http or {}})


async def async_setup_passkeys(
    hass: Any,
    start_web: bool = True,
    http: dict[str, Any] | None = None,
    **settings: Any,
) -> MockConfigEntry:
    """Set up the integration as if the user had finished its dialog."""
    if start_web:
        await async_setup_web_and_auth(hass, http)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=f"Passkey Auth ({RP_ID})",
        data={**SETTINGS, **settings},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    return entry


async def async_register(
    client: Any, key: SoftwareAuthenticator, **body: Any
) -> dict[str, Any]:
    """Register a key like the panel and return the details it shows."""
    response = await client.post(f"{API}/register/options")
    options = await response.json()
    response = await client.post(
        f"{API}/register/verify",
        json={
            "challenge_id": options["challenge_id"],
            "credential": key.create(options["publicKey"]),
            **body,
        },
    )
    result = await response.json()
    assert response.status == 200, result
    return result["credential"]


async def async_login_options(client: Any, **hints: Any) -> dict[str, Any]:
    """Ask for a sign-in request like a visitor of the sign-in page."""
    response = await client.post(f"{API}/login/options", json=hints)
    assert response.status == 200
    return await response.json()


async def async_submit(client: Any, challenge_id: str, assertion: Any) -> dict[str, Any]:
    """Send an answer through Core's own login flow and return the result."""
    client_id = str(client.make_url("/"))
    response = await client.post(
        "/auth/login_flow",
        json={
            "client_id": client_id,
            "redirect_uri": client_id,
            "handler": [DOMAIN, None],
        },
    )
    flow = await response.json()
    response = await client.post(
        f"/auth/login_flow/{flow['flow_id']}",
        json={
            "client_id": client_id,
            "challenge_id": challenge_id,
            "assertion": json.dumps(assertion),
        },
    )
    if response.status == 413:  # Core 2026.12 turns down oversized requests itself.
        return {"type": "too_large"}
    assert response.status == 200
    return await response.json()


async def async_can_sign_in(
    client: Any, key: SoftwareAuthenticator, **forged: Any
) -> bool:
    """Try a complete sign-in with a key."""
    options = await async_login_options(client)
    result = await async_submit(
        client, options["challenge_id"], key.get(options["publicKey"], **forged)
    )
    return result["type"] == "create_entry"
