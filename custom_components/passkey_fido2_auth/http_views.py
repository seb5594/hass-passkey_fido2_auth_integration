"""HTTP API for registering, managing, and signing in with passkeys."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .const import API_BASE_PATH, ATTRIBUTION_TEXT, ATTRIBUTION_URL, LOGIN_PAGE_PATH
from .domain import (
    PasskeyDomainError,
    StoredPasskeyCredential,
    automatic_label,
    clean_label,
)
from .runtime import get_runtime

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .runtime import PasskeyRuntime

# Longest account hint accepted by the public options endpoint.
MAX_HINT_LENGTH = 128


async def async_json_body(request: web.Request) -> dict[str, Any]:
    """Return the JSON object of a request; anything else counts as empty."""
    if not request.can_read_body:
        return {}
    try:
        body = await request.json()
    except (ValueError, RecursionError):
        return {}
    return body if isinstance(body, dict) else {}


def error_response(code: str, message: str, status: int) -> web.Response:
    """Refuse a request with a code for clients and a message for people."""
    return web.json_response(
        {"error": code, "message": message, "attribution": ATTRIBUTION_TEXT},
        status=status,
    )


def _choose_label(
    body: dict[str, Any],
    credential: StoredPasskeyCredential,
    own_credentials: list[StoredPasskeyCredential],
) -> str:
    """Use the name the user typed, or name the passkey after its provider."""
    return clean_label(body.get("label")) or automatic_label(
        credential.storage,
        taken=[item.label for item in own_credentials if item is not credential],
        fallback=body.get("fallback_label"),
    )


class PasskeyView(HomeAssistantView):
    """Base for views that need the loaded config entry.

    Home Assistant cannot unregister views. They outlive a reloaded or removed
    entry and therefore look up its current state for every request.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    async def _async_runtime(self) -> PasskeyRuntime:
        runtime = get_runtime(self._hass)
        if runtime is None:
            raise web.HTTPNotFound()
        await runtime.repository.async_load()
        return runtime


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
        """Read the hints and ignore everything malformed."""
        body = await async_json_body(request)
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


class SignInRequestView(PasskeyView):
    """Base for the public views that let a visitor begin a sign-in.

    Requests never list credential IDs of other accounts. Only in external key
    mode, and only when the visitor names an account (by username or by its
    pending MFA login flow), the IDs of that single account are returned so
    older non-discoverable security keys can answer.
    """

    async def _async_begin_sign_in(
        self, runtime: PasskeyRuntime, request: web.Request
    ) -> dict[str, Any]:
        """Return the options for navigator.credentials.get() and their challenge."""
        if not runtime.repository.list_all():
            raise PasskeyDomainError(
                "No passkeys are registered yet. Sign in with your password first.",
                code="no_credentials_registered",
            )

        username_lookup = runtime.webauthn.external_keys_only
        allowed_credentials = (
            await self._async_credentials_for_scope(
                runtime, await LoginOptionsScope.async_from_request(request)
            )
            if username_lookup
            else []
        )
        challenge_id, options = runtime.webauthn.begin_authentication(
            allowed_credentials
        )
        runtime.prepare_verification(self._hass)
        return {
            "challenge_id": challenge_id,
            "publicKey": options,
            "username_lookup": username_lookup,
        }

    async def _async_credentials_for_scope(
        self, runtime: PasskeyRuntime, scope: LoginOptionsScope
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
            for credential in runtime.repository.list_for_user(user_id)
        ]


class PasskeyLoginOptionsView(SignInRequestView):
    """Unauthenticated endpoint issuing the request for a sign-in."""

    url = f"{API_BASE_PATH}/login/options"
    name = "api:passkey_fido2_auth:login_options"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Return options for navigator.credentials.get()."""
        runtime = await self._async_runtime()
        try:
            options = await self._async_begin_sign_in(runtime, request)
        except PasskeyDomainError as err:
            return error_response(err.code, str(err), status=404)
        return web.json_response(
            {
                **options,
                "attribution": ATTRIBUTION_TEXT,
                "attribution_url": ATTRIBUTION_URL,
            }
        )


class PasskeyLoginPageView(HomeAssistantView):
    """Serve the standalone passkey sign-in page outside Core's fixed one."""

    url = LOGIN_PAGE_PATH
    name = "api:passkey_fido2_auth:login_page"
    requires_auth = False

    def __init__(self, document: str) -> None:
        self._document = document

    async def get(self, request: web.Request) -> web.Response:
        """Return the page. It links to versioned assets, so it is not cached."""
        return web.Response(
            text=self._document,
            content_type="text/html",
            headers={"Cache-Control": "no-cache"},
        )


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


class PasskeyRegisterOptionsView(PasskeyView):
    """Start registering a passkey for the signed-in user."""

    url = f"{API_BASE_PATH}/register/options"
    name = "api:passkey_fido2_auth:register_options"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Return options for navigator.credentials.create()."""
        user = request["hass_user"]
        runtime = await self._async_runtime()
        body = await async_json_body(request)
        challenge_id, options = runtime.webauthn.begin_registration(
            user_id=user.id,
            username=user.name or user.id,
            existing_credentials=runtime.repository.list_for_user(user.id),
            security_key=body.get("security_key") is True,
            discoverable=body.get("discoverable") is not False,
        )
        runtime.prepare_verification(self._hass)
        return web.json_response(
            {
                "challenge_id": challenge_id,
                "publicKey": options,
                "attribution": ATTRIBUTION_TEXT,
            }
        )


class PasskeyRegisterVerifyView(PasskeyView):
    """Verify a new passkey, name it, and save it."""

    url = f"{API_BASE_PATH}/register/verify"
    name = "api:passkey_fido2_auth:register_verify"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Store the passkey if every check passes."""
        user = request["hass_user"]
        runtime = await self._async_runtime()
        body = await async_json_body(request)
        response = body.get("credential")
        if not isinstance(response, dict):
            return error_response(
                "invalid_request", "The passkey response is missing.", 400
            )

        try:
            credential = await self._hass.async_add_executor_job(
                runtime.webauthn.complete_registration,
                str(body.get("challenge_id", "")),
                user.id,
                user.name or user.id,
                response,
            )
            credential.label = _choose_label(
                body, credential, runtime.repository.list_for_user(user.id)
            )
            await runtime.repository.async_add(credential)
        except PasskeyDomainError as err:
            return error_response(err.code, str(err), 400)

        return web.json_response(
            {
                "status": "registered",
                "credential": credential.to_public_dict(),
                "attribution": ATTRIBUTION_TEXT,
            }
        )


class PasskeyCredentialsView(PasskeyView):
    """List, rename, and remove the passkeys of the signed-in user."""

    url = f"{API_BASE_PATH}/credentials"
    name = "api:passkey_fido2_auth:credentials"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Return public details of the user's own passkeys."""
        user = request["hass_user"]
        runtime = await self._async_runtime()
        return web.json_response(
            {
                "credentials": [
                    credential.to_public_dict()
                    for credential in runtime.repository.list_for_user(user.id)
                ],
                "external_keys_only": runtime.webauthn.external_keys_only,
                "attribution": ATTRIBUTION_TEXT,
                "attribution_url": ATTRIBUTION_URL,
            }
        )

    async def patch(self, request: web.Request) -> web.Response:
        """Rename a passkey; an empty name restores the detected one."""
        user = request["hass_user"]
        runtime = await self._async_runtime()
        body = await async_json_body(request)
        own_credentials = runtime.repository.list_for_user(user.id)
        credential = next(
            (
                item
                for item in own_credentials
                if item.credential_id == body.get("credential_id")
            ),
            None,
        )
        if credential is None:
            return error_response("not_found", "This passkey does not exist.", 404)

        await runtime.repository.async_rename(
            credential, _choose_label(body, credential, own_credentials)
        )
        return web.json_response({"credential": credential.to_public_dict()})

    async def delete(self, request: web.Request) -> web.Response:
        """Remove a passkey, unless the user still needs it for MFA."""
        user = request["hass_user"]
        runtime = await self._async_runtime()
        body = await async_json_body(request)
        credential_id = str(body.get("credential_id", ""))
        if runtime.mfa_module is None:
            removed = await runtime.repository.async_remove(
                credential_id, user_id=user.id
            )
        else:
            result = await runtime.mfa_module.async_remove_credential(
                credential_id, user_id=user.id
            )
            if result == "protected":
                return error_response(
                    "last_passkey_required_for_mfa",
                    "Disable Passkey / WebAuthn MFA or register another passkey "
                    "before removing this one.",
                    status=409,
                )
            removed = result == "removed"
        if not removed:
            return error_response("not_found", "This passkey does not exist.", 404)
        return web.json_response({"status": "deleted"})
