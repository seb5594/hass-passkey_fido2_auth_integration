"""HTTP API that passes a sign-in from the Companion App to the browser and back."""

from __future__ import annotations

from functools import wraps
from ipaddress import IPv4Address, IPv6Address, IPv6Network, ip_address
from typing import TYPE_CHECKING, Any, Awaitable, Callable

from aiohttp import web
from homeassistant.util.network import is_local

from .application.app_sign_ins import ANY_NETWORK
from .const import API_BASE_PATH, LOGIN_PAGE_PATH
from .domain import PasskeyDomainError
from .http_views import SignInRequestView, async_json_body, error_response

if TYPE_CHECKING:
    from .application import AppSignIns
    from .runtime import PasskeyRuntime

# A real answer has about one kilobyte and waits in memory for the app.
_MAX_ANSWER_LENGTH = 8_192

_STATUS_CODES = {
    "app_other_network": 403,
    "app_sign_in_disabled": 403,
    "invalid_request": 400,
}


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


def _origin_for_browser(request: web.Request, allowed_origins: list[str]) -> str:
    """Return the address passkeys work with, preferably the one the app uses."""
    current = request.headers.get("Origin", "")
    return current if current in allowed_origins else allowed_origins[0]


def _read_answer(body: dict[str, Any]) -> dict[str, str]:
    """Return the answer of the browser. The sign-in of the app verifies it."""
    answer = {key: body.get(key) for key in ("challenge_id", "assertion")}
    if not all(
        isinstance(value, str) and 0 < len(value) <= _MAX_ANSWER_LENGTH
        for value in answer.values()
    ):
        raise PasskeyDomainError(
            "The passkey response is missing or too large.", code="invalid_request"
        )
    return answer


def _explain_refusals(
    handler: Callable[..., Awaitable[web.Response]],
) -> Callable[..., Awaitable[web.Response]]:
    """Answer with the code of the problem if a handler refuses a request."""

    @wraps(handler)
    async def async_handle(
        view: _AppSignInView, request: web.Request, **match_info: str
    ) -> web.Response:
        try:
            return await handler(view, request, **match_info)
        except PasskeyDomainError as err:
            return error_response(err.code, str(err), _STATUS_CODES.get(err.code, 404))

    return async_handle


class _AppSignInView(SignInRequestView):
    """Base for all views; nothing works unless an administrator allowed it."""

    requires_auth = False

    async def _async_sign_ins(self) -> tuple[PasskeyRuntime, AppSignIns]:
        runtime = await self._async_runtime()
        if runtime.app_sign_ins is None:
            raise PasskeyDomainError(
                "Signing in to the app through the browser is not allowed.",
                code="app_sign_in_disabled",
            )
        return runtime, runtime.app_sign_ins


class PasskeyAppSignInsView(_AppSignInView):
    """Lets the app ask for help."""

    url = f"{API_BASE_PATH}/app_sign_in"
    name = "api:passkey_fido2_auth:app_sign_ins"

    @_explain_refusals
    async def post(self, request: web.Request) -> web.Response:
        """Prepare a sign-in for the browser and tell the app where to open it."""
        runtime, sign_ins = await self._async_sign_ins()
        network = network_for_answer(request)
        options = await self._async_begin_sign_in(runtime, request)
        sign_in_id, secret = sign_ins.start(network, options)
        origin = _origin_for_browser(request, runtime.webauthn.allowed_origins)
        return web.json_response(
            {"sign_in_id": sign_in_id, "secret": secret, "origin": origin}
        )


class PasskeyAppSignInView(_AppSignInView):
    """One sign-in. Its ID may show up in logs, so only the secret opens the answer."""

    url = f"{API_BASE_PATH}/app_sign_in/{{sign_in_id}}"
    name = "api:passkey_fido2_auth:app_sign_in"

    @_explain_refusals
    async def get(self, request: web.Request, sign_in_id: str) -> web.Response:
        """Tell the browser which request the authenticator has to sign."""
        _, sign_ins = await self._async_sign_ins()
        return web.json_response(
            sign_ins.request_for_browser(sign_in_id, network_of(request))
        )

    @_explain_refusals
    async def put(self, request: web.Request, sign_in_id: str) -> web.Response:
        """Take the signed answer from the browser."""
        _, sign_ins = await self._async_sign_ins()
        answer = _read_answer(await async_json_body(request))
        sign_ins.submit_answer(sign_in_id, network_of(request), answer)
        return web.json_response({"status": "answered"})

    @_explain_refusals
    async def post(self, request: web.Request, sign_in_id: str) -> web.Response:
        """Give the answer to the app that knows the secret."""
        _, sign_ins = await self._async_sign_ins()
        body = await async_json_body(request)
        answer = sign_ins.collect_answer(sign_in_id, str(body.get("secret", "")))
        return web.json_response({"answer": answer})


class PasskeyOpenChromeView(_AppSignInView):
    """Sends the app to Chrome. A web page may not open Chrome's scheme by itself."""

    url = f"{API_BASE_PATH}/open_chrome"
    name = "api:passkey_fido2_auth:open_chrome"

    @_explain_refusals
    async def get(self, request: web.Request) -> web.Response:
        """Redirect to the sign-in page, with the query as the task for the page."""
        runtime, _ = await self._async_sign_ins()
        origin = request.query.get("origin")
        if origin not in runtime.webauthn.allowed_origins:
            raise PasskeyDomainError(
                "This is not an address of this Home Assistant.", code="invalid_request"
            )
        page = f"{origin}{LOGIN_PAGE_PATH}#{request.rel_url.raw_query_string}"
        location = f"googlechrome://navigate?url={page}"
        return web.Response(status=302, headers={"Location": location})
