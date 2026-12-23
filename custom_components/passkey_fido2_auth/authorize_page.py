"""Add passkey support to Core's own sign-in page.

Core serves /auth/authorize as a fixed document without the modules of integrations.
A wrapper around that single route adds a few script tags. It relies on private aiohttp
attributes. If they change, Core's page stays as it is and /auth/passkey_fido2_auth
still works.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import web

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

_PAGE_PATH = "/auth/authorize"
_SCRIPT_MARKER = "data-passkey-fido2-auth"
_SCRIPTS = (
    "passkey-messages.js",
    "passkey-auth-login.js",
    "passkey-companion-app.js",
    "passkey-auth-redirect.js",
)

# These describe Core's file. Its missing extension would even turn the page into
# a download.
_FILE_HEADERS = (
    "Accept-Ranges",
    "Content-Disposition",
    "Content-Length",
    "Content-Type",
    "ETag",
    "Last-Modified",
)


def add_scripts(document: str, assets_url: str) -> str:
    """Insert the passkey scripts before the end of the page body."""
    end_of_body = document.lower().rfind("</body>")
    if end_of_body < 0 or _SCRIPT_MARKER in document:
        return document
    tags = "".join(
        f'<script defer src="{assets_url}/{name}" {_SCRIPT_MARKER}></script>\n'
        for name in _SCRIPTS
    )
    return document[:end_of_body] + tags + document[end_of_body:]


class AuthorizePage:
    """Wraps the route of Core's sign-in page while the integration is loaded."""

    def __init__(self, hass: HomeAssistant, assets_url: str) -> None:
        self._hass = hass
        self._assets_url = assets_url
        self._core_handler: Any = None
        self._attached = False
        self._core_document = b""
        self._document = b""

    def attach(self) -> bool:
        """Add the scripts; returns False if this Core serves the page differently."""
        if self._core_handler is None:
            route = self._find_route()
            if route is None:
                return False
            self._core_handler = route._handler
            route._handler = self._async_handle
        self._attached = True
        return True

    def detach(self) -> None:
        """Show Core's page unchanged again.

        The route stays wrapped, because others may have wrapped it as well.
        """
        self._attached = False

    def _find_route(self) -> Any:
        try:
            for resource in self._hass.http.app.router.resources():
                if getattr(resource, "canonical", None) != _PAGE_PATH:
                    continue
                for route in resource:
                    if route.method in ("GET", "*") and callable(route._handler):
                        return route
        except (AttributeError, TypeError):
            _LOGGER.debug("Core's sign-in page cannot be extended", exc_info=True)
        return None

    async def _async_handle(self, request: web.Request) -> web.StreamResponse:
        """Return Core's page with the passkey scripts."""
        response = await self._core_handler(request)
        if not self._attached or request.method != "GET" or response.status != 200:
            return response

        core_document = await self._async_read(response)
        if core_document != self._core_document:
            self._core_document = core_document
            self._document = self._extend(core_document)
        if not self._document:
            return response

        headers = response.headers.copy()
        for name in _FILE_HEADERS:
            headers.popall(name, None)
        return web.Response(
            body=self._document,
            headers=headers,
            content_type="text/html",
            charset="utf-8",
        )

    async def _async_read(self, response: Any) -> bytes:
        """Return the document behind a response; a file is read only once."""
        body = getattr(response, "body", None)
        if isinstance(body, bytes):
            return body
        path = getattr(response, "_path", None)
        if path is None or self._core_document:
            return self._core_document
        try:
            return await self._hass.async_add_executor_job(Path(path).read_bytes)
        except OSError:
            _LOGGER.debug("Core's sign-in page could not be read", exc_info=True)
            return b""

    def _extend(self, core_document: bytes) -> bytes:
        """Return the extended document, or nothing if it looks unfamiliar."""
        try:
            document = core_document.decode("utf-8")
        except UnicodeDecodeError:
            return b""
        extended = add_scripts(document, self._assets_url)
        return b"" if extended == document else extended.encode("utf-8")
