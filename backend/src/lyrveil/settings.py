"""Typed, immutable deployment settings read once from the LYRVEIL_* environment variables at startup."""

import re
from ipaddress import AddressValueError, IPv4Address
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "LYRVEIL_"
_HEX_TOKEN = re.compile(r"[0-9a-fA-F]{64}")
# The names a browser on this machine uses for the published port; the only ones the Host check accepts.
_LOOPBACK_NAMES = ("localhost", "127.0.0.1")
# The ports browsers omit from Host and Origin, for `http://` and for `https://`.
_IMPLICIT_HTTP_PORT = 80
_IMPLICIT_HTTPS_PORT = 443
# A DNS host name of lowercase letters, digits and hyphens in dot-separated labels, such as `home-pc.local`.
_HOST_NAME = re.compile(r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*")
_LAN_ADDRESS_ERROR = "must be this computer's IPv4 address or host name on the home network"

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class SettingsError(Exception):
    """A deployment setting is missing or invalid.

    The message names every offending variable with the reason, and never contains a value, because a value may be
    the control token.
    """


def parse_lan_address(value: str) -> str:
    """Returns a home-network address, an IPv4 address or a host name, in the one form Lyrveil compares: lowercase.

    Raises ValueError, without the value in the message, for loopback, unspecified and `localhost` addresses and for
    a malformed name. A host name keeps the app on one URL when the router hands the computer a new address (ADR
    0053). The certificate tool applies the same rule (ADR 0093).
    """
    name = value.lower()
    try:
        address = IPv4Address(name)
    except AddressValueError:
        numeric = name.replace(".", "").isdigit()
        loopback = name == "localhost" or name.endswith(".localhost")
        if numeric or loopback or not _HOST_NAME.fullmatch(name):
            raise ValueError(_LAN_ADDRESS_ERROR) from None
        return name
    if address.is_loopback or address.is_unspecified:
        raise ValueError(_LAN_ADDRESS_ERROR)
    return str(address)


class Settings(BaseSettings):
    """The deployment settings of docs/configuration.md that the backend reads.

    Values come from the process environment only: Compose passes `.env` through `env_file`, and no `.env` is read
    inside the container. Variables without the prefix, and `LYRVEIL_BACKUP_DIR` and `LYRVEIL_BACKUP_KEEP`, which only
    the Windows scripts read, are ignored. Instances are frozen.
    """

    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, frozen=True, extra="ignore")

    bind_address: IPv4Address = IPv4Address("127.0.0.1")
    http_port: int = Field(default=4200, ge=1, le=65535)
    control_token: SecretStr
    tz: str = "Europe/Rome"
    log_level: LogLevel = "INFO"
    allow_low_memory: bool = False
    model_licenses_accepted: bool = False
    # Opt-in access from other devices of the home network (ADR 0053): both set, or neither. The address is an IPv4
    # address or a host name such as `home-pc.local`, stored lowercase.
    lan_address: str | None = None
    lan_key: SecretStr | None = None
    # The port of the same LAN address over HTTPS (ADR 0093), or None when HTTPS is off. Needs the two values above.
    https_port: int | None = Field(default=None, ge=1, le=65535)

    @field_validator("control_token")
    @classmethod
    def _check_control_token(cls, value: SecretStr) -> SecretStr:
        # setup.cmd writes 32 random bytes as hex; anything else is a placeholder or a damaged file.
        if not _HEX_TOKEN.fullmatch(value.get_secret_value()):
            raise ValueError("must be 64 hexadecimal characters, as written by setup.cmd")
        return value

    @field_validator("tz")
    @classmethod
    def _check_time_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        # A folder name such as "Europe" raises OSError, a path or an empty name raises ValueError.
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise ValueError("must be an IANA time zone name") from None
        return value

    @field_validator("lan_address", "lan_key", "https_port", mode="before")
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        # `.env` writes an unset optional value as an empty assignment.
        return None if value == "" else value

    @field_validator("lan_address")
    @classmethod
    def _check_lan_address(cls, value: str | None) -> str | None:
        return None if value is None else parse_lan_address(value)

    @field_validator("lan_key")
    @classmethod
    def _check_lan_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not _HEX_TOKEN.fullmatch(value.get_secret_value()):
            raise ValueError("must be 64 hexadecimal characters")
        return value

    @model_validator(mode="after")
    def _check_lan_pair(self) -> "Settings":
        if (self.lan_address is None) != (self.lan_key is None):
            raise ValueError("LYRVEIL_LAN_ADDRESS and LYRVEIL_LAN_KEY must be set together")
        return self

    @model_validator(mode="after")
    def _check_https_port(self) -> "Settings":
        """HTTPS serves only the LAN address, and its Host must differ from the one of the HTTP port: the backend
        tells the two apart by the Host alone, and 80 and 443 are both left out of it."""
        if self.https_port is None:
            return self
        if self.lan_address is None:
            raise ValueError("LYRVEIL_HTTPS_PORT needs LYRVEIL_LAN_ADDRESS and LYRVEIL_LAN_KEY")
        if self.https_port == self.http_port:
            raise ValueError("LYRVEIL_HTTPS_PORT and LYRVEIL_HTTP_PORT must differ")
        if self.https_port == _IMPLICIT_HTTPS_PORT and self.http_port == _IMPLICIT_HTTP_PORT:
            raise ValueError("LYRVEIL_HTTPS_PORT cannot be 443 while LYRVEIL_HTTP_PORT is 80")
        return self

    @property
    def lan_host(self) -> str | None:
        """The Host of the app on the home network, `<lan_address>:<http_port>`, or None when LAN access is off.

        On port 80 it is the bare address, because browsers leave the default port out of Host.
        """
        if self.lan_address is None:
            return None
        return self.lan_address if self.http_port == _IMPLICIT_HTTP_PORT else f"{self.lan_address}:{self.http_port}"

    @property
    def lan_https_host(self) -> str | None:
        """The Host of the same address over HTTPS, `<lan_address>:<https_port>`, or the bare address on port 443.
        None when HTTPS is off."""
        if self.lan_address is None or self.https_port is None:
            return None
        return self.lan_address if self.https_port == _IMPLICIT_HTTPS_PORT else f"{self.lan_address}:{self.https_port}"

    @property
    def zone(self) -> ZoneInfo:
        """The time zone of time context and scheduling."""
        return ZoneInfo(self.tz)

    @property
    def allowed_hosts(self) -> tuple[str, ...]:
        """The Host values of the local app: `localhost` and `127.0.0.1` on `http_port` (docs/security.md).

        Port 80 also allows the bare names, because browsers leave the default port out of Host. Any other name is
        refused; the LAN address of ADR 0053 is not in this list, because it passes only with the pairing cookie
        (`lan_host`).
        """
        hosts = tuple(f"{name}:{self.http_port}" for name in _LOOPBACK_NAMES)
        return (*hosts, *_LOOPBACK_NAMES) if self.http_port == _IMPLICIT_HTTP_PORT else hosts

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        """The Origin values of the local app: `http://` followed by each of `allowed_hosts`."""
        return tuple(f"http://{host}" for host in self.allowed_hosts)


def load_settings() -> Settings:
    """Returns the settings read from the environment.

    Raises SettingsError naming each missing or invalid variable, so startup stops before anything else runs.
    """
    try:
        return Settings()
    except ValidationError as error:
        problems = []
        for item in error.errors(include_url=False, include_input=False, include_context=False):
            field = str(item["loc"][0]) if item["loc"] else "*"
            problems.append(f"{ENV_PREFIX}{field.upper()}: {item['msg']}")
        raise SettingsError("Invalid deployment settings: " + "; ".join(problems)) from None
