"""Settings of a config entry, shared by the config flow and the setup."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Mapping, NamedTuple

from .const import (
    AUTHENTICATOR_MODE_ALL,
    CONF_ALLOW_APP_SIGN_IN,
    CONF_ALLOWED_ORIGINS,
    CONF_AUTHENTICATOR_MODE,
    CONF_REQUIRE_USER_VERIFICATION,
    CONF_RP_ID,
    CONF_RP_NAME,
    DEFAULT_RP_NAME,
)
from .domain import normalize_domain, split_origins

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry


class PasskeySettings(NamedTuple):
    """Validated or stored settings in their final form."""

    rp_id: str
    rp_name: str
    allowed_origins: list[str]
    require_user_verification: bool
    authenticator_mode: str
    allow_app_sign_in: bool

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PasskeySettings:
        """Read form input or stored data; missing values keep their old meaning."""
        return cls(
            rp_id=normalize_domain(str(data[CONF_RP_ID])),
            rp_name=str(data.get(CONF_RP_NAME, "")).strip() or DEFAULT_RP_NAME,
            allowed_origins=split_origins(str(data[CONF_ALLOWED_ORIGINS])),
            require_user_verification=bool(data.get(CONF_REQUIRE_USER_VERIFICATION)),
            authenticator_mode=str(
                data.get(CONF_AUTHENTICATOR_MODE, AUTHENTICATOR_MODE_ALL)
            ),
            allow_app_sign_in=bool(data.get(CONF_ALLOW_APP_SIGN_IN)),
        )

    @classmethod
    def from_entry(cls, entry: ConfigEntry) -> PasskeySettings:
        """Combine the setup data with later changes from the options."""
        return cls.from_dict({**entry.data, **entry.options})

    def to_dict(self) -> dict[str, Any]:
        """Return the form Home Assistant stores."""
        return {
            CONF_RP_ID: self.rp_id,
            CONF_RP_NAME: self.rp_name,
            CONF_ALLOWED_ORIGINS: ", ".join(self.allowed_origins),
            CONF_REQUIRE_USER_VERIFICATION: self.require_user_verification,
            CONF_AUTHENTICATOR_MODE: self.authenticator_mode,
            CONF_ALLOW_APP_SIGN_IN: self.allow_app_sign_in,
        }
