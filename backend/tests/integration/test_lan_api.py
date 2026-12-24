"""T-VOC-01, backend part: the state of HTTPS on the home network and the certificate a phone downloads (ADR 0093)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from lyrveil.main import create_app
from lyrveil.settings import Settings

APP_URL = "http://localhost:4200"
LAN = "/api/v1/lan"
CERTIFICATE = "/api/v1/lan/certificate"
FINGERPRINT = ":".join(["AB"] * 32)
ROOT = b"-----BEGIN CERTIFICATE-----\nroot\n-----END CERTIFICATE-----\n"


def write_certificate(folder: Path, address: str, left: timedelta) -> datetime:
    """Writes the files of a certificate for `address` that ends after `left`, and returns that moment."""
    expires_at = (datetime.now(UTC) + left).replace(microsecond=0)
    folder.mkdir(exist_ok=True)
    (folder / "root.crt").write_bytes(ROOT)
    (folder / "server.crt").write_bytes(b"server")
    (folder / "server.key").write_bytes(b"private key")
    summary = {"address": address, "fingerprint": FINGERPRINT, "expires_at": expires_at.isoformat()}
    (folder / "certificate.json").write_text(json.dumps(summary), encoding="utf-8")
    return expires_at


def client_of(folder: Path, *, address: str | None = "home-pc.local", https_port: int | None = 4243) -> TestClient:
    """The app as this computer sees it, with LAN access and HTTPS as given."""
    settings = Settings(
        control_token=SecretStr("ab" * 32),
        lan_address=address,
        lan_key=None if address is None else SecretStr("cd" * 32),
        https_port=https_port,
    )
    app = create_app(settings, engine=None, control_probe=lambda: False, lan_certificate_folder=folder)
    return TestClient(app, base_url=APP_URL)


def test_with_https_off_the_state_says_so_and_there_is_no_certificate(tmp_path: Path) -> None:
    # A certificate left by an earlier use is not served once HTTPS is off.
    write_certificate(tmp_path, "home-pc.local", timedelta(days=800))
    nothing = {"https": "off", "http_url": None, "https_url": None, "fingerprint": None, "expires_at": None}
    without_lan = client_of(tmp_path, address=None, https_port=None)
    assert without_lan.get(LAN).json() == nothing
    assert without_lan.get(CERTIFICATE).status_code == 404
    with_lan = client_of(tmp_path, https_port=None)
    assert with_lan.get(LAN).json() == {**nothing, "http_url": "http://home-pc.local:4200"}
    assert with_lan.get(CERTIFICATE).status_code == 404


def test_the_state_names_the_two_addresses_the_fingerprint_and_the_end(tmp_path: Path) -> None:
    expires_at = write_certificate(tmp_path, "home-pc.local", timedelta(days=800))
    body = client_of(tmp_path).get(LAN).json()
    assert datetime.fromisoformat(body.pop("expires_at")) == expires_at
    assert body == {
        "https": "ready",
        "http_url": "http://home-pc.local:4200",
        "https_url": "https://home-pc.local:4243",
        "fingerprint": FINGERPRINT,
    }


@pytest.mark.parametrize(
    ("address", "left", "state"),
    [
        ("home-pc.local", timedelta(days=31), "ready"),
        ("home-pc.local", timedelta(days=29), "expiring"),
        ("home-pc.local", timedelta(minutes=-1), "expired"),
        ("192.168.1.10", timedelta(days=800), "wrong_address"),
    ],
)
def test_the_state_follows_the_certificate(tmp_path: Path, address: str, left: timedelta, state: str) -> None:
    write_certificate(tmp_path, address, left)
    assert client_of(tmp_path).get(LAN).json()["https"] == state


@pytest.mark.parametrize("lost", ["root.crt", "server.crt", "server.key", "certificate.json"])
def test_an_incomplete_certificate_counts_as_missing(tmp_path: Path, lost: str) -> None:
    write_certificate(tmp_path, "home-pc.local", timedelta(days=800))
    (tmp_path / lost).unlink()
    client = client_of(tmp_path)
    body = client.get(LAN).json()
    assert (body["https"], body["fingerprint"], body["expires_at"]) == ("missing", None, None)
    assert client.get(CERTIFICATE).status_code == 404


@pytest.mark.parametrize("text", ["", "{", "[]", '{"address": "home-pc.local"}', '{"address": "a", "expires_at": 3}'])
def test_a_damaged_summary_counts_as_missing(tmp_path: Path, text: str) -> None:
    write_certificate(tmp_path, "home-pc.local", timedelta(days=800))
    (tmp_path / "certificate.json").write_text(text, encoding="utf-8")
    assert client_of(tmp_path).get(LAN).json()["https"] == "missing"


def test_a_certificate_made_while_the_app_runs_is_served_at_once(tmp_path: Path) -> None:
    folder = tmp_path / "lan-tls"
    client = client_of(folder)
    assert client.get(LAN).json()["https"] == "missing"
    write_certificate(folder, "home-pc.local", timedelta(days=800))
    assert client.get(LAN).json()["https"] == "ready"
    answer = client.get(CERTIFICATE)
    assert answer.status_code == 200
    assert answer.content == ROOT
    # The type and the file name that make a phone offer to install it.
    assert answer.headers["content-type"] == "application/x-x509-ca-cert"
    assert answer.headers["content-disposition"] == 'attachment; filename="lyrveil.crt"'
    assert answer.headers["cache-control"] == "no-store"
    # The security headers do not depend on the route.
    assert answer.headers["x-content-type-options"] == "nosniff"
