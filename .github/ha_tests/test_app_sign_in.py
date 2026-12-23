"""The browser asks for the passkey, but the Companion App signs in."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qsl

import pytest
from tests_support.passkey_integration import (
    API,
    ORIGIN,
    async_register,
    async_setup_passkeys,
    async_submit,
    new_key,
)

from custom_components.passkey_fido2_auth.app_sign_in_views import (
    network_for_answer,
    network_of,
)
from custom_components.passkey_fido2_auth.application.app_sign_ins import ANY_NETWORK
from custom_components.passkey_fido2_auth.domain import PasskeyDomainError

APP_SIGN_IN = f"{API}/app_sign_in"
# The integration sits behind a reverse proxy that passes on the address of visitors.
PROXY = {"use_x_forwarded_for": True, "trusted_proxies": ["127.0.0.1"]}
HOME = "203.0.113.7"
ELSEWHERE = "198.51.100.9"
HOME_WIFI = "192.168.1.20"


class Visitor:
    """A program that reaches Home Assistant from one address."""

    def __init__(self, client: Any, address: str | None = HOME) -> None:
        self._client = client
        self._headers = {"X-Forwarded-For": address} if address else {}

    async def request(
        self, method: str, path: str = "", **options: Any
    ) -> tuple[int, dict[str, Any]]:
        """Send a request and return the status with the answer."""
        headers = {**self._headers, **options.pop("headers", {})}
        response = await self._client.request(
            method, f"{APP_SIGN_IN}{path}", headers=headers, **options
        )
        return response.status, await response.json()


@pytest.fixture
async def home(hass, hass_client):
    """Home Assistant with one passkey and permission to use the browser."""
    await async_setup_passkeys(hass, http=PROXY, allow_app_sign_in=True)
    client = await hass_client()
    key = new_key()
    await async_register(client, key)
    return SimpleNamespace(client=client, key=key, app=Visitor(client))


async def _async_start(app: Visitor, **options: Any) -> dict[str, Any]:
    status, sign_in = await app.request("POST", **options)
    assert status == 200
    return sign_in


async def _async_answer(browser: Visitor, key: Any, sign_in: dict[str, Any]) -> Any:
    """Do what the page in the browser does and return the status of both steps."""
    path = f"/{sign_in['sign_in_id']}"
    status, options = await browser.request("GET", path)
    if status != 200:
        return status, None
    answer = {
        "challenge_id": options["challenge_id"],
        "assertion": json.dumps(key.get(options["publicKey"])),
    }
    return status, (await browser.request("PUT", path, json=answer))[0]


async def _async_collect(app: Visitor, sign_in: dict[str, Any], **forged: Any) -> Any:
    return await app.request(
        "POST",
        f"/{sign_in['sign_in_id']}",
        json={"secret": sign_in["secret"], **forged},
    )


async def test_app_signs_in_with_the_answer_of_the_browser(home) -> None:
    sign_in = await _async_start(home.app, headers={"Origin": ORIGIN})
    assert sign_in["origin"] == ORIGIN
    assert await _async_collect(home.app, sign_in) == (200, {"answer": None})

    browser = Visitor(home.client)
    assert await _async_answer(browser, home.key, sign_in) == (200, 200)
    status, result = await _async_collect(home.app, sign_in)

    assert status == 200
    answer = result["answer"]
    login = await async_submit(
        home.client, answer["challenge_id"], json.loads(answer["assertion"])
    )
    assert login["type"] == "create_entry"


async def test_foreign_key_does_not_sign_in_through_the_browser(home) -> None:
    sign_in = await _async_start(home.app)
    stranger = new_key()

    await _async_answer(Visitor(home.client), stranger, sign_in)
    _, result = await _async_collect(home.app, sign_in)

    answer = result["answer"]
    login = await async_submit(
        home.client, answer["challenge_id"], json.loads(answer["assertion"])
    )
    assert login["type"] == "form"


async def test_link_sent_by_an_attacker_elsewhere_does_not_work(home) -> None:
    """Otherwise the victim's passkey would sign in the app of the attacker."""
    attacker = Visitor(home.client, ELSEWHERE)
    sign_in = await _async_start(attacker)

    victim = Visitor(home.client)
    status, refusal = await victim.request("GET", f"/{sign_in['sign_in_id']}")
    assert (status, refusal["error"]) == (403, "app_other_network")
    answer = {"challenge_id": "challenge", "assertion": "{}"}
    status, refusal = await victim.request(
        "PUT", f"/{sign_in['sign_in_id']}", json=answer
    )
    assert (status, refusal["error"]) == (403, "app_other_network")
    assert await _async_collect(attacker, sign_in) == (200, {"answer": None})


async def test_attacker_cannot_pretend_to_be_at_home(home) -> None:
    attacker = Visitor(home.client, f"{HOME_WIFI}, {ELSEWHERE}")
    sign_in = await _async_start(attacker)

    assert await _async_answer(Visitor(home.client), home.key, sign_in) == (403, None)


@pytest.mark.parametrize("browser", [HOME, ELSEWHERE, None])
async def test_app_at_home_is_answered_through_the_public_address(
    home, browser: str | None
) -> None:
    """The app uses the local address, where passkeys do not work."""
    app = Visitor(home.client, HOME_WIFI)
    sign_in = await _async_start(app)

    answered = await _async_answer(Visitor(home.client, browser), home.key, sign_in)

    assert answered == (200, 200)
    assert (await _async_collect(app, sign_in))[1]["answer"]


@pytest.mark.parametrize("secret", [None, "", "guess", ["list"]])
async def test_link_alone_does_not_reveal_the_answer(home, secret: Any) -> None:
    sign_in = await _async_start(home.app)
    await _async_answer(Visitor(home.client), home.key, sign_in)

    status, refusal = await _async_collect(home.app, sign_in, secret=secret)

    assert (status, refusal["error"]) == (404, "app_sign_in_expired")
    assert (await _async_collect(home.app, sign_in))[1]["answer"]


async def test_answer_is_handed_out_once(home) -> None:
    sign_in = await _async_start(home.app)
    browser = Visitor(home.client)
    await _async_answer(browser, home.key, sign_in)

    assert await _async_answer(browser, home.key, sign_in) == (404, None)
    assert (await _async_collect(home.app, sign_in))[1]["answer"]
    assert (await _async_collect(home.app, sign_in))[0] == 404


@pytest.mark.parametrize(
    "answer",
    [
        None,
        {"challenge_id": "challenge"},
        {"challenge_id": "challenge", "assertion": {"id": "key"}},
        {"challenge_id": "challenge", "assertion": "x" * 10_000},
        {"challenge_id": "x" * 10_000, "assertion": "{}"},
    ],
)
async def test_malformed_answers_are_not_kept(home, answer: Any) -> None:
    sign_in = await _async_start(home.app)

    status, refusal = await home.app.request(
        "PUT", f"/{sign_in['sign_in_id']}", json=answer
    )

    assert (status, refusal["error"]) == (400, "invalid_request")
    assert await _async_collect(home.app, sign_in) == (200, {"answer": None})


async def test_browser_opens_the_configured_address(home) -> None:
    """The app may use the local address, but passkeys only work with the public one."""
    sign_in = await _async_start(
        home.app, headers={"Origin": "http://homeassistant.local:8123"}
    )

    assert sign_in["origin"] == ORIGIN


async def test_visitors_without_an_address_are_refused(home) -> None:
    """Behind a proxy that hides them, everybody would seem to be in one network."""
    hidden = Visitor(home.client, address=None)

    status, refusal = await hidden.request("POST")
    assert (status, refusal["error"]) == (404, "app_network_unknown")

    sign_in = await _async_start(home.app)
    assert await _async_answer(hidden, home.key, sign_in) == (403, None)


async def test_nothing_works_without_permission(hass, hass_client) -> None:
    entry = await async_setup_passkeys(hass, http=PROXY)
    client = await hass_client()
    await async_register(client, new_key())
    app = Visitor(client)

    for method, path in (("POST", ""), ("GET", "/x"), ("PUT", "/x"), ("POST", "/x")):
        status, refusal = await app.request(method, path, json={})
        assert (status, refusal["error"]) == (403, "app_sign_in_disabled")

    options = {**entry.data, "allow_app_sign_in": True}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done()
    assert (await app.request("POST"))[0] == 200


async def test_server_opens_chrome_with_its_own_page_only(home) -> None:
    url = f"{API}/open_chrome"
    query = {"origin": ORIGIN, "app": "android", "id": "sign-in #1&app=x"}

    response = await home.client.get(url, params=query, allow_redirects=False)

    assert response.status == 302
    page, _, task = response.headers["Location"].partition("#")
    assert page == f"googlechrome://navigate?url={ORIGIN}/auth/passkey_fido2_auth"
    assert dict(parse_qsl(task)) == query

    for origin in ("https://evil.example", f"{ORIGIN}.evil.example", ""):
        query["origin"] = origin
        refusal = await home.client.get(url, params=query, allow_redirects=False)
        assert refusal.status == 400


async def test_app_learns_that_nobody_has_a_passkey(hass, hass_client) -> None:
    await async_setup_passkeys(hass, http=PROXY, allow_app_sign_in=True)

    status, refusal = await Visitor(await hass_client()).request("POST")

    assert (status, refusal["error"]) == (404, "no_credentials_registered")


@pytest.mark.parametrize(
    "remote, network",
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("192.168.1.20", "192.168.1.20"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::2", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("fe80::1%eth0", "fe80::/64"),
    ],
)
def test_programs_on_one_device_share_a_network(remote: str, network: str) -> None:
    assert network_of(_FakeRequest(remote)) == network
    # Core before 0.115 keeps the address of the proxy in the usual place.
    assert network_of(_FakeRequest("172.30.33.5", ha_real_ip=remote)) == network


@pytest.mark.parametrize(
    "remote", [None, "", "127.0.0.1", "::1", "::ffff:127.0.0.1", "x"]
)
def test_shared_addresses_prove_nothing(remote: str | None) -> None:
    assert network_of(_FakeRequest(remote)) is None
    with pytest.raises(PasskeyDomainError) as refusal:
        network_for_answer(_FakeRequest(remote))
    assert refusal.value.code == "app_network_unknown"


@pytest.mark.parametrize(
    "remote, network",
    [
        (HOME_WIFI, ANY_NETWORK),
        ("::ffff:192.168.1.20", ANY_NETWORK),
        (HOME, HOME),
        # Phones of strangers share these addresses in the network of a mobile provider.
        ("100.64.0.7", "100.64.0.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
    ],
)
def test_only_an_app_at_home_is_answered_from_anywhere(
    remote: str, network: str
) -> None:
    assert network_for_answer(_FakeRequest(remote)) == network


class _FakeRequest(dict):
    """The two places where a request keeps the address of the visitor."""

    def __init__(self, remote: str | None, **fields: Any) -> None:
        super().__init__(**fields)
        self.remote = remote
