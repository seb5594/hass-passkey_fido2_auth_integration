"""Keep useful performance values visible after Home Assistant warnings."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

GITHUB_DIR = Path(__file__).resolve().parents[1]
if str(GITHUB_DIR) not in sys.path:
    sys.path.insert(0, str(GITHUB_DIR))

from tests_support.performance_reporting import read_performance_metrics


@pytest.fixture
def hass_client_no_auth(hass, aiohttp_client, hass_client):
    """A visitor without a session; test packages for Core 2021.9 and older lack this one.

    `hass_client` only takes part because it opens the local network for the test.
    """

    async def connect():
        return await aiohttp_client(hass.http.app)

    return connect


@pytest.hookimpl(trylast=True)
def pytest_terminal_summary(terminalreporter, exitstatus, config) -> None:
    """Repeat measured values at the end so CI log truncation cannot hide them."""
    metrics = read_performance_metrics(os.environ.get("GITHUB_STEP_SUMMARY"))
    if not metrics:
        return

    terminalreporter.write_sep("-", "Performance measurements")
    for metric in metrics:
        terminalreporter.write_line(metric)
