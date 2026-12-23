"""The address of a visitor tells whether app and browser may work together."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.passkey_fido2_auth.app_sign_in_views import (
    network_for_answer,
    network_of,
)
from custom_components.passkey_fido2_auth.application.app_sign_ins import ANY_NETWORK
from custom_components.passkey_fido2_auth.domain import PasskeyDomainError

HOME = "203.0.113.7"
HOME_WIFI = "192.168.1.20"


class FakeRequest(dict):
    """The two places where a request keeps the address of the visitor."""

    def __init__(self, remote: str | None, **fields: Any) -> None:
        super().__init__(**fields)
        self.remote = remote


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
    assert network_of(FakeRequest(remote)) == network
    # Core before 0.115 keeps the address of the proxy in the usual place.
    assert network_of(FakeRequest("172.30.33.5", ha_real_ip=remote)) == network


@pytest.mark.parametrize(
    "remote", [None, "", "127.0.0.1", "::1", "::ffff:127.0.0.1", "x"]
)
def test_shared_addresses_prove_nothing(remote: str | None) -> None:
    assert network_of(FakeRequest(remote)) is None
    with pytest.raises(PasskeyDomainError) as refusal:
        network_for_answer(FakeRequest(remote))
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
    assert network_for_answer(FakeRequest(remote)) == network
