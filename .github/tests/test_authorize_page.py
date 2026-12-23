"""Core's sign-in page gets a few scripts and keeps working without them."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

from aiohttp import web

from custom_components.passkey_fido2_auth.authorize_page import (
    AuthorizePage,
    add_scripts,
)

ASSETS_URL = "/passkey_fido2_auth_static/1"
PAGE = "<html><body>Core login</body></html>"


class FakeHass:
    """Offers only what the page needs from Home Assistant."""

    def __init__(self, router: Any) -> None:
        self.http = SimpleNamespace(app=SimpleNamespace(router=router))
        self.file_reads = 0

    async def async_add_executor_job(self, function: Any, *args: Any) -> Any:
        self.file_reads += 1
        return function(*args)


def _app(handler: Any) -> web.Application:
    app = web.Application()
    app.router.add_get("/auth/authorize", handler)
    return app


async def _open(app: web.Application, method: str = "GET") -> web.StreamResponse:
    route = next(
        route
        for resource in app.router.resources()
        for route in resource
        if route.method == "GET"
    )
    return await route._handler(SimpleNamespace(method=method))


def test_scripts_are_added_once_and_in_order() -> None:
    extended = add_scripts(PAGE, ASSETS_URL)
    positions = [
        extended.index(f"{ASSETS_URL}/{name}.js")
        for name in (
            "passkey-auth-login",
            "passkey-companion-app",
            "passkey-auth-redirect",
        )
    ]

    assert positions == sorted(positions)
    assert positions[-1] < extended.index("</body>")
    assert add_scripts(extended, ASSETS_URL) == extended


def test_unfamiliar_documents_stay_untouched() -> None:
    assert add_scripts("<p>No body</p>", ASSETS_URL) == "<p>No body</p>"


def test_core_file_is_read_once_and_served_as_a_page(tmp_path) -> None:
    file = tmp_path / "authorize"
    file.write_text(PAGE, encoding="utf-8")

    async def core_page(request: Any) -> web.StreamResponse:
        return web.FileResponse(
            file,
            headers={
                "Content-Disposition": 'attachment; filename="authorize"',
                "Content-Type": "application/octet-stream",
                "X-Frame-Options": "SAMEORIGIN",
            },
        )

    async def scenario() -> None:
        app = _app(core_page)
        hass = FakeHass(app.router)
        page = AuthorizePage(hass, ASSETS_URL)
        assert page.attach()

        for _ in range(2):
            response = await _open(app)
            assert response.content_type == "text/html"
            assert response.charset == "utf-8"
            assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
            assert "Content-Disposition" not in response.headers
            assert response.body.count(b"data-passkey-fido2-auth") == 4
        assert hass.file_reads == 1

        page.detach()
        assert isinstance(await _open(app), web.FileResponse)

    asyncio.run(scenario())


def test_generated_pages_are_extended_after_every_change() -> None:
    documents = ["<body>One</body>", "<body>Two</body>"]

    async def core_page(request: Any) -> web.StreamResponse:
        return web.Response(text=documents.pop(0), content_type="text/html")

    async def scenario() -> None:
        app = _app(core_page)
        assert AuthorizePage(FakeHass(app.router), ASSETS_URL).attach()

        assert b"One" in (await _open(app)).body
        assert b"Two" in (await _open(app)).body

    asyncio.run(scenario())


def test_errors_and_other_methods_pass_through() -> None:
    async def core_page(request: Any) -> web.StreamResponse:
        status = 200 if request.method == "HEAD" else 503
        return web.Response(text=PAGE, status=status)

    async def scenario() -> None:
        app = _app(core_page)
        assert AuthorizePage(FakeHass(app.router), ASSETS_URL).attach()

        for method in ("GET", "HEAD"):
            assert (await _open(app, method)).text == PAGE

    asyncio.run(scenario())


def test_reloading_never_wraps_the_page_twice() -> None:
    """Another integration may have wrapped the route in between."""

    async def core_page(request: Any) -> web.StreamResponse:
        return web.Response(text=PAGE, content_type="text/html")

    async def scenario() -> None:
        app = _app(core_page)
        page = AuthorizePage(FakeHass(app.router), ASSETS_URL)
        page.attach()
        route = next(iter(next(iter(app.router.resources()))))
        wrapped = route._handler

        async def someone_else(request: Any) -> web.StreamResponse:
            return await wrapped(request)

        route._handler = someone_else
        for _ in range(5):
            page.detach()
            assert page.attach()

        assert (await _open(app)).body.count(b"data-passkey-fido2-auth") == 4

    asyncio.run(scenario())


def test_changed_core_keeps_its_own_page() -> None:
    assert not AuthorizePage(FakeHass(SimpleNamespace()), ASSETS_URL).attach()
    assert not AuthorizePage(
        FakeHass(web.Application().router), ASSETS_URL
    ).attach()
