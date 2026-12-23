"""Register a security key and sign in with it at a genuine, running Home Assistant.

The compatibility workflow calls this after each of its two starts, see `start_check` in
ha-compatibility.json. The address and an access token arrive in the environment.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

from tests_support.software_authenticator import SoftwareAuthenticator

API = "/api/passkey_fido2_auth"
ORIGIN = os.environ["HASS_ORIGIN"]


def post(path: str, body: dict[str, Any], *, signed_in: bool = False) -> dict[str, Any]:
    """Send JSON to Home Assistant and return its answer."""
    headers = {"Content-Type": "application/json"}
    if signed_in:
        headers["Authorization"] = f"Bearer {os.environ['HASS_TOKEN']}"
    request = urllib.request.Request(
        ORIGIN + path, data=json.dumps(body).encode(), headers=headers
    )
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with direct.open(request, timeout=30) as response:
        return json.load(response)


def register(key: SoftwareAuthenticator) -> None:
    """Add the key to the signed-in user, like the passkey panel does."""
    options = post(f"{API}/register/options", {}, signed_in=True)
    post(
        f"{API}/register/verify",
        {
            "challenge_id": options["challenge_id"],
            "credential": key.create(options["publicKey"]),
        },
        signed_in=True,
    )


def sign_in(key: SoftwareAuthenticator, **forged: Any) -> str:
    """Answer the login flow without a password and return how it ended."""
    options = post(f"{API}/login/options", {})
    client_id = f"{ORIGIN}/"
    flow = post(
        "/auth/login_flow",
        {
            "client_id": client_id,
            "redirect_uri": client_id,
            "handler": ["passkey_fido2_auth", None],
        },
    )
    result = post(
        f"/auth/login_flow/{flow['flow_id']}",
        {
            "client_id": client_id,
            "challenge_id": options["challenge_id"],
            "assertion": json.dumps(key.get(options["publicKey"], **forged)),
        },
    )
    return result["type"]


def main() -> None:
    """Fail loudly unless the registered key signs in and a stranger's key does not."""
    key = SoftwareAuthenticator("localhost", ORIGIN)
    register(key)
    assert sign_in(key) == "create_entry", "The registered key cannot sign in"

    stranger = SoftwareAuthenticator("localhost", ORIGIN)
    assert sign_in(stranger) == "form", "An unknown key can sign in"


if __name__ == "__main__":
    main()
