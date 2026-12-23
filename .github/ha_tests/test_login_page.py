"""Public pages and the sign-in itself against a genuine Home Assistant Core."""

from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
import threading
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import AsyncMock, Mock

from homeassistant.auth.models import Credentials
from homeassistant.setup import async_setup_component
from tests_support.passkey_integration import (
    API,
    async_login_options,
    async_register,
    async_setup_passkeys,
    async_setup_web_and_auth,
    new_key,
)
from tests_support.performance_reporting import report_performance_metric

from custom_components.passkey_fido2_auth.const import DATA_ASSETS_URL, DOMAIN

_PERFORMANCE_REPEAT_COUNT = 5
_LOGIN_PAIRS_PER_REPEAT = 100
_REPOSITORY = Path(__file__).resolve().parents[2]


def _assets_url(hass) -> str:
    return hass.data[DOMAIN][DATA_ASSETS_URL]


def _p95(samples: list[float]) -> float:
    return sorted(samples)[ceil(len(samples) * 0.95) - 1]


def test_setup_does_not_load_the_cryptography() -> None:
    """Start-up only pays for what most starts need; a sign-in loads the rest."""
    program = (
        "import sys\n"
        "import homeassistant.bootstrap\n"
        "from custom_components.passkey_fido2_auth import application, http_views\n"
        "from custom_components.passkey_fido2_auth import auth_provider, services\n"
        "print([name for name in sys.modules if name.split('.')[0] == 'fido2'])\n"
    )

    result = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", program],
        cwd=str(_REPOSITORY),
        stdout=subprocess.PIPE,
        universal_newlines=True,
        check=True,
    )

    assert result.stdout.strip() == "[]"


async def test_cryptography_runs_outside_the_event_loop(
    hass, hass_client, monkeypatch, capsys
) -> None:
    """Loading and checking take milliseconds in which nothing else would run."""
    from custom_components.passkey_fido2_auth.application import WebAuthnService

    await async_setup_passkeys(hass)
    client = await hass_client()
    threads: dict[str, set[int]] = {}
    for name in ("prepare", "complete_registration", "complete_authentication"):

        def record(self, *args, _name=name, _call=getattr(WebAuthnService, name)):
            threads.setdefault(_name, set()).add(threading.get_ident())
            return _call(self, *args)

        monkeypatch.setattr(WebAuthnService, name, record)

    started = perf_counter()
    key = new_key()
    await async_register(client, key)
    first_use_ms = (perf_counter() - started) * 1000
    assert await _async_sign_in(client, key)

    assert set(threads) == {
        "prepare",
        "complete_registration",
        "complete_authentication",
    }
    for used in threads.values():
        assert threading.get_ident() not in used
    with capsys.disabled():
        report_performance_metric(
            "Passkey performance: first registration after a start="
            f"{first_use_ms:.2f} ms (loads the cryptography once)"
        )


async def _async_sign_in(client, key, **flow_options) -> dict:
    """Sign in through Core's login flow and return its final step."""
    client_id = str(client.make_url("/"))
    options = await async_login_options(client)
    response = await client.post(
        "/auth/login_flow",
        json={
            "client_id": client_id,
            "redirect_uri": f"{client_id}?auth_callback=1",
            "handler": [DOMAIN, None],
            **flow_options,
        },
    )
    assert response.status == 200
    flow = await response.json()
    response = await client.post(
        f"/auth/login_flow/{flow['flow_id']}",
        json={
            "client_id": client_id,
            "challenge_id": options["challenge_id"],
            "assertion": json.dumps(key.get(options["publicKey"])),
        },
    )
    assert response.status == 200
    result = await response.json()
    assert result["type"] == "create_entry", result
    return result


async def test_login_page_is_available_before_authentication(
    hass, hass_client_no_auth
) -> None:
    """The page links to versioned files, so updates arrive despite long caching."""
    await async_setup_passkeys(hass)
    client = await hass_client_no_auth()

    response = await client.get("/auth/passkey_fido2_auth")
    page = await response.text()

    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-cache"
    assert "{{" not in page
    assert f"{_assets_url(hass)}/passkey-login-page.js" in page


async def test_browser_files_are_public_and_cached(hass, hass_client_no_auth) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client_no_auth()

    for name, content_type in (
        ("passkey-login-page.js", "javascript"),
        ("locales/de.json", "application/json"),
        ("logo.png", "image/png"),
    ):
        response = await client.get(f"{_assets_url(hass)}/{name}")
        assert response.status == 200, name
        assert "max-age=" in response.headers["Cache-Control"], name
        assert content_type in response.headers["Content-Type"], name


async def test_only_browser_files_are_public(hass, hass_client_no_auth) -> None:
    await async_setup_passkeys(hass)
    client = await hass_client_no_auth()

    for path in ("missing.js", "../manifest.json", "%2e%2e/manifest.json", "%2Fetc/passwd"):
        response = await client.get(f"{_assets_url(hass)}/{path}")
        assert response.status in (400, 403, 404), path


async def test_files_are_served_on_cores_without_static_path_config(
    hass, hass_client_no_auth
) -> None:
    from custom_components.passkey_fido2_auth import web_assets

    await async_setup_web_and_auth(hass)
    files = await hass.async_add_executor_job(web_assets._list_files)
    hass.http.register_view(web_assets.PasskeyAssetView("/own_view", files))
    client = await hass_client_no_auth()

    for name in ("passkey-login-page.js", "locales/de.json"):
        response = await client.get(f"/own_view/{name}")
        assert response.status == 200, name
    assert "max-age=" in response.headers["Cache-Control"]
    for path in ("missing.js", "%2e%2e%2fmanifest.json"):
        assert (await client.get(f"/own_view/{path}")).status in (400, 404), path


async def test_core_authorize_page_contains_the_passkey_redirect(
    hass, hass_client, monkeypatch
) -> None:
    """Verify the bridge on Core's public authorize page throughout the matrix."""
    from homeassistant.components import frontend as frontend_component
    from homeassistant.components import http as http_component

    # Older Core versions start a real TCP listener as soon as the frontend is
    # set up. The compatibility harness blocks network sockets; the aiohttp
    # test client can serve the registered Core routes without that listener.
    if hasattr(http_component, "start_http_server_and_save_config"):
        monkeypatch.setattr(
            http_component,
            "start_http_server_and_save_config",
            AsyncMock(),
        )

    await async_setup_web_and_auth(hass)
    # Core 2021.5 stumbles when it stops a listener that never started.
    hass.http.stop = AsyncMock()
    # Setting up the whole frontend also boots onboarding and analytics. Some
    # older Core pins require optional telemetry wheels that the isolated test
    # environment intentionally does not install. Set up only the Core modules
    # needed to register its real /auth/authorize route.
    assert await async_setup_component(hass, "websocket_api", {})
    assert await frontend_component.async_setup(hass, {})
    await async_setup_passkeys(hass, start_web=False)

    client = await hass_client()
    response = await client.get("/auth/authorize")

    assert response.status == 200
    assert response.content_type == "text/html"
    assert response.charset == "utf-8"
    assert "Content-Disposition" not in response.headers
    html = await response.text()
    for name in ("passkey-messages.js", "passkey-auth-login.js", "passkey-auth-redirect.js"):
        assert (
            f'<script defer src="{_assets_url(hass)}/{name}" data-passkey-fido2-auth></script>'
        ) in html


async def test_android_asset_links_are_public_and_include_official_signing_keys(
    hass, hass_client
) -> None:
    """Android Credential Manager can verify official Companion builds here."""
    await async_setup_passkeys(hass)

    client = await hass_client()
    response = await client.get("/.well-known/assetlinks.json")

    assert response.status == 200
    assert response.content_type == "application/json"
    statements = await response.json()
    assert {item["target"]["package_name"] for item in statements} == {
        "io.homeassistant.companion.android",
        "io.homeassistant.companion.android.minimal",
    }
    assert all(
        "delegate_permission/common.get_login_creds" in item["relation"]
        for item in statements
    )


async def test_login_options_report_empty_credentials_without_auth(
    hass, hass_client
) -> None:
    """The public options endpoint gives a clear response before any key exists."""
    await async_setup_passkeys(hass)

    client = await hass_client()
    response = await client.post(f"{API}/login/options")

    assert response.status == 404
    assert (await response.json())["error"] == "no_credentials_registered"


async def test_auth_provider_starts_a_native_home_assistant_login_flow(
    hass, hass_client
) -> None:
    """The passkey provider must be selectable by HA's public login-flow endpoint."""
    await async_setup_passkeys(hass)
    assert any(provider.type == DOMAIN for provider in hass.auth.auth_providers)

    client = await hass_client()
    client_id = str(client.make_url("/"))
    response = await client.post(
        "/auth/login_flow",
        json={
            "client_id": client_id,
            "redirect_uri": client_id,
            "handler": [DOMAIN, None],
        },
    )

    assert response.status == 200
    flow = await response.json()
    assert flow["type"] == "form"
    assert flow["handler"] == [DOMAIN, None]
    assert {field["name"] for field in flow["data_schema"]} == {
        "challenge_id",
        "assertion",
    }


async def test_auth_provider_links_passkeys_to_the_existing_user(hass) -> None:
    """The first passkey login must not create a duplicate Home Assistant user."""
    await async_setup_passkeys(hass)
    user = await hass.auth.async_create_user("Existing Passkey User")
    provider = hass.auth.get_auth_provider(DOMAIN, None)
    assert provider is not None

    credentials = await provider.async_get_or_create_credentials({"user_id": user.id})

    assert credentials.is_new is False
    assert credentials.data["user_id"] == user.id
    assert await hass.auth.async_get_user_by_credentials(credentials) is user


async def test_sign_in_leads_to_a_token_of_the_same_user(hass, hass_client) -> None:
    """The whole way a browser goes, with PKCE where Core supports it."""
    await async_setup_passkeys(hass)
    client = await hass_client()
    key = new_key()
    registered = await async_register(client, key)
    response = await client.get("/.well-known/oauth-authorization-server")
    metadata = await response.json() if response.status == 200 else {}
    pkce = "S256" in metadata.get("code_challenge_methods_supported", [])
    verifier = "A" * 43
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    result = await _async_sign_in(
        client,
        key,
        **(
            {"code_challenge": challenge, "code_challenge_method": "S256"}
            if pkce
            else {}
        ),
    )
    response = await client.post(
        "/auth/token",
        data={
            "client_id": str(client.make_url("/")),
            "grant_type": "authorization_code",
            "code": result["result"],
            **({"code_verifier": verifier} if pkce else {}),
        },
    )

    assert response.status == 200
    access_token = (await response.json())["access_token"]
    refresh_token = hass.auth.async_validate_access_token(access_token)
    if hasattr(refresh_token, "__await__"):
        refresh_token = await refresh_token
    assert refresh_token.user.id == registered["user_id"]
    users = [user for user in await hass.auth.async_get_users() if user.is_active]
    assert len([user for user in users if user.id == registered["user_id"]]) == 1


async def test_auth_provider_reuses_credentials_asynchronously(hass) -> None:
    """Existing provider credentials are awaited before a passkey login completes."""
    await async_setup_passkeys(hass)
    provider = hass.auth.get_auth_provider(DOMAIN, None)
    assert provider is not None

    credential = Credentials(
        auth_provider_type=DOMAIN,
        auth_provider_id=None,
        data={"user_id": "existing-user"},
    )
    provider.async_credentials = AsyncMock(return_value=[credential])
    provider.async_create_credentials = Mock()

    result = await provider.async_get_or_create_credentials(
        {"user_id": "existing-user"}
    )

    assert result is credential
    provider.async_credentials.assert_awaited_once()
    provider.async_create_credentials.assert_not_called()


async def test_core_only_login_flow_baseline_under_100ms(
    hass, hass_client, capsys
) -> None:
    """Measure Home Assistant's built-in login flow with the integration disabled."""
    await async_setup_web_and_auth(hass)
    client = await hass_client()
    client_id = str(client.make_url("/"))
    baseline_login_flow_samples: list[float] = []
    for _ in range(30):
        started = perf_counter()
        response = await client.post(
            "/auth/login_flow",
            json={
                "client_id": client_id,
                "redirect_uri": client_id,
                "handler": ["homeassistant", None],
            },
        )
        assert response.status == 200
        await response.json()
        baseline_login_flow_samples.append((perf_counter() - started) * 1000)

    baseline_login_flow_p95 = _p95(baseline_login_flow_samples)
    with capsys.disabled():
        report_performance_metric(
            "Core-only login-flow baseline p95="
            f"{baseline_login_flow_p95:.2f} ms (30 requests)"
        )
    assert baseline_login_flow_p95 < 100


async def test_setup_and_login_options_meet_performance_budgets(
    hass, hass_client, capsys
) -> None:
    """Enforce setup and non-cryptographic login endpoint latency budgets."""
    entry = await async_setup_passkeys(hass)
    client = await hass_client()
    client_id = str(client.make_url("/"))
    setup_samples: list[float] = []

    for _ in range(3):
        assert await hass.config_entries.async_unload(entry.entry_id)
        started = perf_counter()
        assert await hass.config_entries.async_setup(entry.entry_id)
        setup_samples.append((perf_counter() - started) * 1000)

    setup_p95 = _p95(setup_samples)
    assert setup_p95 < 50, (
        f"Passkey config-entry setup p95: {setup_p95:.2f} ms (limit 50 ms)"
    )

    native_flow_samples: list[float] = []
    passkey_flow_samples: list[float] = []
    handlers = (["homeassistant", None], [DOMAIN, None])
    repeat_overheads: list[float] = []
    for _ in range(_PERFORMANCE_REPEAT_COUNT):
        native_repeat: list[float] = []
        passkey_repeat: list[float] = []
        for index in range(_LOGIN_PAIRS_PER_REPEAT):
            order = handlers if index % 2 == 0 else handlers[::-1]
            for handler in order:
                started = perf_counter()
                response = await client.post(
                    "/auth/login_flow",
                    json={
                        "client_id": client_id,
                        "redirect_uri": client_id,
                        "handler": handler,
                    },
                )
                assert response.status == 200
                await response.json()
                sample = (perf_counter() - started) * 1000
                samples = (
                    native_repeat if handler[0] == "homeassistant" else passkey_repeat
                )
                samples.append(sample)
        native_flow_samples.extend(native_repeat)
        passkey_flow_samples.extend(passkey_repeat)
        repeat_overheads.append(
            (median(passkey_repeat) / median(native_repeat) - 1) * 100
        )

    native_flow_p95 = _p95(native_flow_samples)
    login_flow_p95 = _p95(passkey_flow_samples)
    flow_overhead_percent = median(repeat_overheads)
    assert login_flow_p95 < 100, (
        f"Passkey login-flow p95: {login_flow_p95:.2f} ms (limit 100 ms)"
    )
    assert flow_overhead_percent <= 5, (
        "Passkey login-flow median overhead against the interleaved Core provider "
        f"is {flow_overhead_percent:.1f}% (repeats {repeat_overheads!r}; limit 5%)"
    )

    await async_register(client, new_key())
    options_samples: list[float] = []
    for _ in range(30):
        started = perf_counter()
        response = await client.post(f"{API}/login/options")
        assert response.status == 200
        await response.json()
        options_samples.append((perf_counter() - started) * 1000)

    options_p95 = _p95(options_samples)
    with capsys.disabled():
        flow_request_count = _PERFORMANCE_REPEAT_COUNT * _LOGIN_PAIRS_PER_REPEAT
        report_performance_metric(
            "Passkey performance: config-entry setup p95="
            f"{setup_p95:.2f} ms (3 reloads); Core login-flow p95="
            f"{native_flow_p95:.2f} ms ({flow_request_count} requests); "
            "passkey login-flow p95="
            f"{login_flow_p95:.2f} ms ({flow_request_count} requests); "
            "paired median overhead="
            f"{flow_overhead_percent:+.1f}%; login-options HTTP p95="
            f"{options_p95:.2f} ms (30 requests)"
        )
    assert options_p95 < 100, (
        f"Login-options HTTP p95: {options_p95:.2f} ms (limit 100 ms)"
    )
