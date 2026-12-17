"""HTTP API views for WebAuthn login challenges & YubiKey / Passkey registration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .const import (
    API_BASE_PATH,
    ATTRIBUTION_TEXT,
    ATTRIBUTION_URL,
    LOGIN_PAGE_PATH,
    STATIC_BASE_URL,
)
from .domain import PasskeyDomainError, StoredPasskeyCredential
from .infrastructure import CredentialRepository

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .webauthn_loader import LazyWebAuthnService

# Longest account hint accepted by the public options endpoint.
MAX_HINT_LENGTH = 128

# Fixed file list for the legacy asset view. Keeping it static avoids a
# directory scan on the event loop and never exposes files added later.
FRONTEND_ASSET_FILENAMES = frozenset(
    {
        "logo.png",
        "passkey-auth-login.js",
        "passkey-auth-redirect.js",
        "passkey-login-page.js",
        "passkey-login.css",
        "passkey-login.html",
        "passkey-manager-panel.js",
        "passkey-panel-translations.json",
    }
)


@dataclass(frozen=True)
class LoginOptionsScope:
    """Account hints a visitor may send with a public login options request.

    ``username`` is typed on the standalone sign-in page. ``flow_id`` names a
    Core login flow that already passed the password step and now waits for
    passkey MFA, so only that visitor knows it.
    """

    username: str = ""
    flow_id: str = ""

    @classmethod
    async def async_from_request(cls, request: web.Request) -> LoginOptionsScope:
        if not request.can_read_body:
            return cls()
        try:
            body = await request.json()
        except ValueError:
            return cls()
        if not isinstance(body, dict):
            return cls()
        return cls(
            username=_bounded_text(body.get("username")),
            flow_id=_bounded_text(body.get("flow_id")),
        )


def _bounded_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:MAX_HINT_LENGTH]


def _user_id_waiting_for_mfa(hass: HomeAssistant, flow_id: str) -> str | None:
    """Return the user of a Core login flow that currently shows the MFA step.

    Core has no public accessor for a login flow's user. The lookup is guarded,
    so a changed Core simply falls back to a username-less request.
    """
    if not flow_id:
        return None
    progress = getattr(getattr(hass.auth, "login_flow", None), "_progress", None)
    flow = progress.get(flow_id) if isinstance(progress, dict) else None
    current_step = getattr(flow, "cur_step", None) or {}
    if current_step.get("step_id") != "mfa":
        return None
    user_id = getattr(getattr(flow, "user", None), "id", None)
    return user_id if isinstance(user_id, str) else None


def _normalize_login_name(value: str | None) -> str:
    return (value or "").strip().casefold()


async def _async_user_ids_for_login_name(
    hass: HomeAssistant, login_name: str
) -> set[str]:
    """Find active users whose login username or display name matches."""
    wanted = _normalize_login_name(login_name)
    if not wanted:
        return set()

    user_ids: set[str] = set()
    for user in await hass.auth.async_get_users():
        if not user.is_active or user.system_generated:
            continue
        names = {user.name} | {
            credential.data.get("username") for credential in user.credentials
        }
        if any(_normalize_login_name(name) == wanted for name in names):
            user_ids.add(user.id)
    return user_ids


class PasskeyLoginOptionsView(HomeAssistantView):
    """Unauthenticated endpoint issuing WebAuthn assertion options for the login screen.

    Options never list credential IDs of other accounts. Only in external key
    mode, and only when the visitor names an account (by username or by its
    pending MFA login flow), the IDs of that single account are returned so
    older non-discoverable security keys can answer.
    """

    url = f"{API_BASE_PATH}/login/options"
    name = "api:passkey_fido2_auth:login_options"
    requires_auth = False

    def __init__(
        self,
        hass: HomeAssistant,
        webauthn_service: LazyWebAuthnService,
        repository: CredentialRepository,
    ) -> None:
        self._hass = hass
        self._webauthn = webauthn_service
        self._repo = repository

    async def post(self, request: web.Request) -> web.Response:
        await self._repo.async_load()
        if not self._repo.list_all():
            return web.json_response(
                {
                    "error": "no_credentials_registered",
                    "message": "No Passkeys or YubiKeys are registered yet. Log in with username & password first.",
                    "attribution": ATTRIBUTION_TEXT,
                    "attribution_url": ATTRIBUTION_URL,
                },
                status=404,
            )

        username_lookup = self._webauthn.external_keys_only
        allowed_credentials = (
            await self._async_credentials_for_scope(
                await LoginOptionsScope.async_from_request(request)
            )
            if username_lookup
            else []
        )

        try:
            webauthn = await self._webauthn.async_get()
            challenge_id, options = webauthn.begin_authentication(allowed_credentials)
        except PasskeyDomainError:
            return web.json_response(
                {
                    "error": "too_many_active_challenges",
                    "message": "Too many active sign-in attempts. Wait briefly and try again.",
                    "attribution": ATTRIBUTION_TEXT,
                    "attribution_url": ATTRIBUTION_URL,
                },
                status=429,
            )
        return web.json_response(
            {
                "challenge_id": challenge_id,
                "publicKey": options,
                "username_lookup": username_lookup,
                "attribution": ATTRIBUTION_TEXT,
                "attribution_url": ATTRIBUTION_URL,
            }
        )

    async def _async_credentials_for_scope(
        self, scope: LoginOptionsScope
    ) -> list[StoredPasskeyCredential]:
        """Return the credentials of the named account, or none if unknown."""
        mfa_user_id = _user_id_waiting_for_mfa(self._hass, scope.flow_id)
        user_ids = (
            {mfa_user_id}
            if mfa_user_id
            else await _async_user_ids_for_login_name(self._hass, scope.username)
        )
        return [
            credential
            for user_id in sorted(user_ids)
            for credential in self._repo.list_for_user(user_id)
        ]


class PasskeyLoginPageView(HomeAssistantView):
    """Serve the standalone passkey login UI outside HA's fixed auth page."""

    url = LOGIN_PAGE_PATH
    name = "api:passkey_fido2_auth:login_page"
    requires_auth = False

    def __init__(self, path: Path) -> None:
        self._path = path

    async def get(self, request: web.Request) -> web.Response:
        """Return the same-origin login page for registered passkeys."""
        return web.FileResponse(self._path)


class PasskeyFrontendAssetView(HomeAssistantView):
    """Serve panel and login assets on Core versions without async static paths."""

    url = f"{STATIC_BASE_URL}/{{filename}}"
    name = "api:passkey_fido2_auth:frontend_asset"
    requires_auth = False

    def __init__(self, frontend_dir: Path) -> None:
        self._frontend_dir = frontend_dir
        self._filenames = FRONTEND_ASSET_FILENAMES

    async def get(self, request: web.Request, filename: str) -> web.Response:
        """Return a known frontend file without exposing other filesystem paths."""
        if filename not in self._filenames:
            raise web.HTTPNotFound()
        return web.FileResponse(self._frontend_dir / filename)


class PasskeyAndroidAssetLinksView(HomeAssistantView):
    """Associate this Home Assistant domain with official Android Companion builds."""

    url = "/.well-known/assetlinks.json"
    name = "api:passkey_fido2_auth:android_assetlinks"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        """Publish the Android relationship needed for Credential Manager in WebView."""
        fingerprints = [
            "11:19:4B:A8:09:B4:2D:DF:0E:1A:7D:EC:68:42:A5:9C:7F:F1:11:9C:54:82:E9:5F:EB:FF:D5:C6:01:4D:AA:5A",
            "17:48:52:50:A0:3A:0F:2B:3F:29:2A:05:4F:59:5A:9E:79:4B:EE:F8:0C:F9:10:F7:B3:BB:B8:09:8A:BF:6D:50",
        ]
        apps = [
            "io.homeassistant.companion.android",
            "io.homeassistant.companion.android.minimal",
        ]
        statements = [
            {
                "relation": ["delegate_permission/common.get_login_creds"],
                "target": {
                    "namespace": "android_app",
                    "package_name": package_name,
                    "sha256_cert_fingerprints": (
                        fingerprints
                        if package_name.endswith(".minimal")
                        else fingerprints[:1]
                    ),
                },
            }
            for package_name in apps
        ]
        return web.json_response(
            statements,
            headers={"Cache-Control": "public, max-age=86400"},
        )


class PasskeyRegisterOptionsView(HomeAssistantView):
    """Authenticated endpoint starting YubiKey / Passkey enrollment for current HA user."""

    url = f"{API_BASE_PATH}/register/options"
    name = "api:passkey_fido2_auth:register_options"
    requires_auth = True

    def __init__(
        self,
        webauthn_service: LazyWebAuthnService,
        repository: CredentialRepository,
    ) -> None:
        self._webauthn = webauthn_service
        self._repo = repository

    async def post(self, request: web.Request) -> web.Response:
        user = request["hass_user"]
        await self._repo.async_load()
        existing = self._repo.list_for_user(user.id)
        username = user.name or user.id
        try:
            webauthn = await self._webauthn.async_get()
            challenge_id, options = webauthn.begin_registration(
                user_id=user.id,
                username=username,
                display_name=username,
                existing_credentials=existing,
            )
        except PasskeyDomainError:
            return web.json_response(
                {
                    "error": "too_many_active_challenges",
                    "message": "Too many active sign-in attempts. Wait briefly and try again.",
                    "attribution": ATTRIBUTION_TEXT,
                },
                status=429,
            )
        return web.json_response(
            {
                "challenge_id": challenge_id,
                "publicKey": options,
                "attribution": ATTRIBUTION_TEXT,
            }
        )


class PasskeyRegisterVerifyView(HomeAssistantView):
    """Authenticated endpoint verifying YubiKey / Passkey attestation and saving it."""

    url = f"{API_BASE_PATH}/register/verify"
    name = "api:passkey_fido2_auth:register_verify"
    requires_auth = True

    def __init__(
        self,
        hass: HomeAssistant,
        webauthn_service: LazyWebAuthnService,
        repository: CredentialRepository,
    ) -> None:
        self._hass = hass
        self._webauthn = webauthn_service
        self._repo = repository

    async def post(self, request: web.Request) -> web.Response:
        user = request["hass_user"]
        body: dict[str, Any] = await request.json()
        challenge_id = str(body.get("challenge_id", ""))
        label = str(body.get("label", "Passkey")).strip()[:80] or "Passkey"
        credential_json = body.get("credential")

        if not isinstance(credential_json, dict):
            return web.json_response(
                {"error": "Missing credential payload"}, status=400
            )

        try:
            webauthn = await self._webauthn.async_get()
            stored = await self._hass.async_add_executor_job(
                webauthn.complete_registration,
                challenge_id,
                user.id,
                user.name or user.id,
                label,
                credential_json,
            )
        except PasskeyDomainError as err:
            return web.json_response({"error": str(err)}, status=400)

        await self._repo.async_add(stored)
        return web.json_response(
            {
                "status": "registered",
                "credential": stored.to_public_dict(),
                "attribution": ATTRIBUTION_TEXT,
            }
        )


class PasskeyCredentialsListView(HomeAssistantView):
    """Authenticated endpoint listing and deleting current user's registered keys."""

    url = f"{API_BASE_PATH}/credentials"
    name = "api:passkey_fido2_auth:credentials"
    requires_auth = True

    def __init__(
        self, repository: CredentialRepository, mfa_module: Any | None = None
    ) -> None:
        self._repo = repository
        self._mfa_module = mfa_module

    async def get(self, request: web.Request) -> web.Response:
        user = request["hass_user"]
        await self._repo.async_load()
        creds = [c.to_public_dict() for c in self._repo.list_for_user(user.id)]
        return web.json_response(
            {
                "credentials": creds,
                "attribution": ATTRIBUTION_TEXT,
                "attribution_url": ATTRIBUTION_URL,
            }
        )

    async def delete(self, request: web.Request) -> web.Response:
        user = request["hass_user"]
        body: dict[str, Any] = await request.json()
        credential_id = str(body.get("credential_id", ""))
        if self._mfa_module is not None:
            result = await self._mfa_module.async_remove_credential(
                credential_id, user_id=user.id
            )
            if result == "protected":
                return web.json_response(
                    {
                        "error": "last_passkey_required_for_mfa",
                        "message": "Disable Passkey / WebAuthn MFA or register another passkey before removing this one.",
                    },
                    status=409,
                )
            removed = result == "removed"
        else:
            removed = await self._repo.async_remove(credential_id, user_id=user.id)
        if not removed:
            return web.json_response({"error": "Credential not found"}, status=404)
        return web.json_response({"status": "deleted"})
