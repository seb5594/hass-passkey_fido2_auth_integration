"""Serve the browser files of this integration."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.loader import async_get_integration

from .const import DOMAIN, STATIC_BASE_URL

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

ASSETS_DIR = Path(__file__).parent / "frontend"
_CACHE_HEADERS = {"Cache-Control": "public, max-age=2678400"}


async def async_register_assets(hass: HomeAssistant) -> str:
    """Make the files public and return the URL of their directory.

    The URL contains the version. Browsers can therefore keep every file and still
    load the new ones right after an update.
    """
    integration = await async_get_integration(hass, DOMAIN)
    assets_url = f"{STATIC_BASE_URL}/{integration.manifest.get('version', 'dev')}"
    try:
        from homeassistant.components.http import StaticPathConfig
    except ImportError:  # Core before 2024.7
        files = await hass.async_add_executor_job(_list_files)
        hass.http.register_view(PasskeyAssetView(assets_url, files))
        return assets_url

    await hass.http.async_register_static_paths(
        [StaticPathConfig(assets_url, str(ASSETS_DIR), cache_headers=True)]
    )
    return assets_url


def read_login_page(assets_url: str) -> str:
    """Return the standalone sign-in page with links to the versioned files."""
    page = (ASSETS_DIR / "passkey-login.html").read_text(encoding="utf-8")
    return page.replace("{{ assets_url }}", assets_url)


def _list_files() -> dict[str, Path]:
    return {
        path.relative_to(ASSETS_DIR).as_posix(): path
        for path in ASSETS_DIR.rglob("*")
        if path.is_file()
    }


class PasskeyAssetView(HomeAssistantView):
    """Serve the files on Core releases without asynchronous static paths."""

    name = "api:passkey_fido2_auth:asset"
    requires_auth = False

    def __init__(self, assets_url: str, files: dict[str, Path]) -> None:
        self.url = f"{assets_url}/{{filename:.+}}"
        self._files = files

    async def get(self, request: web.Request, filename: str) -> web.StreamResponse:
        """Return a known file; other paths never reach the file system."""
        path = self._files.get(filename)
        if path is None:
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers=_CACHE_HEADERS)
