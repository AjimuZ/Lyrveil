"""Tests that the deployment settings parse valid values and stop startup with a named, value-free message."""

import pytest

from lyrveil.main import EXIT_INVALID_SETTINGS, main
from lyrveil.settings import SettingsError, load_settings

TOKEN = "0123456789abcdef" * 4


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # Each test starts from a known environment with only a valid token set.
    for name in (
        "LYRVEIL_BIND_ADDRESS",
        "LYRVEIL_HTTP_PORT",
        "LYRVEIL_TZ",
        "LYRVEIL_LOG_LEVEL",
        "LYRVEIL_ALLOW_LOW_MEMORY",
        "LYRVEIL_MODEL_LICENSES_ACCEPTED",
        "LYRVEIL_LAN_ADDRESS",
        "LYRVEIL_LAN_KEY",
        "LYRVEIL_HTTPS_PORT",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LYRVEIL_CONTROL_TOKEN", TOKEN)


def test_defaults_match_the_configuration_document() -> None:
    settings = load_settings()
    assert str(settings.bind_address) == "127.0.0.1"
    assert settings.http_port == 4200
    assert settings.tz == "Europe/Rome"
    assert settings.zone.key == "Europe/Rome"
    assert settings.log_level == "INFO"
    assert settings.allow_low_memory is False
    assert settings.model_licenses_accepted is False
    assert settings.control_token.get_secret_value() == TOKEN
    assert settings.lan_host is None
    assert settings.lan_https_host is None


def test_lan_access_needs_an_address_and_a_key_together(monkeypatch: pytest.MonkeyPatch) -> None:
    # ADR 0053: empty values, as `.env` writes them, leave LAN access off.
    monkeypatch.setenv("LYRVEIL_LAN_ADDRESS", "")
    monkeypatch.setenv("LYRVEIL_LAN_KEY", "")
    assert load_settings().lan_host is None
    monkeypatch.setenv("LYRVEIL_LAN_ADDRESS", "192.168.1.10")
    with pytest.raises(SettingsError, match="must be set together"):
        load_settings()
    monkeypatch.setenv("LYRVEIL_LAN_KEY", "fe" * 32)
    settings = load_settings()
    assert settings.lan_host == "192.168.1.10:4200"
    # The LAN host is never one of the hosts that pass without pairing.
    assert "192.168.1.10:4200" not in settings.allowed_hosts
    monkeypatch.setenv("LYRVEIL_LAN_ADDRESS", "127.0.0.1")
    with pytest.raises(SettingsError, match="home network"):
        load_settings()


def test_https_needs_the_lan_access_and_a_port_of_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    # ADR 0093: an empty value, as `.env` writes it, leaves HTTPS off.
    monkeypatch.setenv("LYRVEIL_HTTPS_PORT", "")
    assert load_settings().https_port is None
    monkeypatch.setenv("LYRVEIL_HTTPS_PORT", "4243")
    with pytest.raises(SettingsError, match="needs LYRVEIL_LAN_ADDRESS"):
        load_settings()
    monkeypatch.setenv("LYRVEIL_LAN_ADDRESS", "home-pc.local")
    monkeypatch.setenv("LYRVEIL_LAN_KEY", "fe" * 32)
    settings = load_settings()
    assert settings.lan_host == "home-pc.local:4200"
    assert settings.lan_https_host == "home-pc.local:4243"
    monkeypatch.setenv("LYRVEIL_HTTPS_PORT", "4200")
    with pytest.raises(SettingsError, match="must differ"):
        load_settings()


def test_the_lan_hosts_leave_out_the_default_ports(monkeypatch: pytest.MonkeyPatch) -> None:
    # A browser sends no port for http on 80 and for https on 443, so the Host check must expect the bare address.
    monkeypatch.setenv("LYRVEIL_LAN_ADDRESS", "192.168.1.10")
    monkeypatch.setenv("LYRVEIL_LAN_KEY", "fe" * 32)
    monkeypatch.setenv("LYRVEIL_HTTPS_PORT", "443")
    settings = load_settings()
    assert (settings.lan_host, settings.lan_https_host) == ("192.168.1.10:4200", "192.168.1.10")
    # With both default ports the two Hosts would be one, and the backend could not tell HTTP from HTTPS.
    monkeypatch.setenv("LYRVEIL_HTTP_PORT", "80")
    with pytest.raises(SettingsError, match="cannot be 443"):
        load_settings()
    monkeypatch.setenv("LYRVEIL_HTTPS_PORT", "4243")
    settings = load_settings()
    assert (settings.lan_host, settings.lan_https_host) == ("192.168.1.10", "192.168.1.10:4243")


@pytest.mark.parametrize("name", ["localhost", "app.localhost", "0.0.0.0", "phone_lan", "192.168.1", "-home-pc.local"])
def test_the_lan_address_refuses_loopback_and_malformed_names(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("LYRVEIL_LAN_KEY", "fe" * 32)
    monkeypatch.setenv("LYRVEIL_LAN_ADDRESS", name)
    with pytest.raises(SettingsError, match=r"LYRVEIL_LAN_ADDRESS: .*home network"):
        load_settings()


def test_the_lan_address_can_be_a_host_name(monkeypatch: pytest.MonkeyPatch) -> None:
    # A host name keeps one URL when the router hands the computer a new IPv4 address.
    monkeypatch.setenv("LYRVEIL_LAN_KEY", "fe" * 32)
    monkeypatch.setenv("LYRVEIL_LAN_ADDRESS", "HOME-PC.local")
    settings = load_settings()
    assert settings.lan_host == "home-pc.local:4200"
    assert "home-pc.local:4200" not in settings.allowed_hosts


def test_the_allowed_hosts_and_origins_are_the_loopback_names_on_the_http_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load_settings()
    assert settings.allowed_hosts == ("localhost:4200", "127.0.0.1:4200")
    assert settings.allowed_origins == ("http://localhost:4200", "http://127.0.0.1:4200")
    monkeypatch.setenv("LYRVEIL_HTTP_PORT", "80")
    # Browsers leave the default port out of Host and Origin.
    assert load_settings().allowed_hosts == ("localhost:80", "127.0.0.1:80", "localhost", "127.0.0.1")
    monkeypatch.setenv("LYRVEIL_BIND_ADDRESS", "192.168.1.10")
    assert "192.168.1.10:80" not in load_settings().allowed_hosts


def test_reads_the_example_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LYRVEIL_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("LYRVEIL_ALLOW_LOW_MEMORY", "true")
    monkeypatch.setenv("LYRVEIL_HTTP_PORT", "4300")
    monkeypatch.setenv("LYRVEIL_BACKUP_DIR", "C:\\Users\\someone\\backups")
    monkeypatch.setenv("LYRVEIL_BACKUP_KEEP", "14")
    settings = load_settings()
    assert settings.log_level == "DEBUG"
    assert settings.allow_low_memory is True
    assert settings.http_port == 4300


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LYRVEIL_LOG_LEVEL", "LOUD"),
        ("LYRVEIL_TZ", "Mars/Olympus"),
        ("LYRVEIL_TZ", "Europe"),
        ("LYRVEIL_HTTP_PORT", "70000"),
        ("LYRVEIL_BIND_ADDRESS", "localhost"),
        ("LYRVEIL_ALLOW_LOW_MEMORY", "perhaps"),
        ("LYRVEIL_CONTROL_TOKEN", "generated-by-setup"),
        ("LYRVEIL_LAN_KEY", "short-key"),
        ("LYRVEIL_HTTPS_PORT", "70000"),
        ("LYRVEIL_LAN_ADDRESS", "phone_lan"),
    ],
)
def test_an_invalid_value_is_named_without_its_value(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(SettingsError) as raised:
        load_settings()
    assert f"{name}:" in str(raised.value)
    assert value not in str(raised.value)


def test_a_missing_token_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LYRVEIL_CONTROL_TOKEN")
    with pytest.raises(SettingsError, match="LYRVEIL_CONTROL_TOKEN: Field required"):
        load_settings()


def test_settings_are_immutable() -> None:
    settings = load_settings()
    with pytest.raises(ValueError, match="frozen"):
        settings.http_port = 1  # type: ignore[misc]


def test_startup_stops_with_status_78_and_the_setting_name(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LYRVEIL_LOG_LEVEL", "LOUD")
    assert main() == EXIT_INVALID_SETTINGS
    assert "LYRVEIL_LOG_LEVEL" in capsys.readouterr().err
