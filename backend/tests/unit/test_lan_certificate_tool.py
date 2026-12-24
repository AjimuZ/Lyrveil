"""T-VOC-01, certificate part: the root and the server certificate of the home network, made with the image's openssl.

The chain is checked as a phone would, and attacked: a second certificate signed with the root's key for another name
must be refused (ADR 0093).
"""

import json
import ssl
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from lyrveil.lan_certificate import certificate_state, read_lan_certificate
from lyrveil.tools.lan_certificate import (
    EXIT_FAILURE,
    EXIT_OK,
    CertificateToolError,
    make_certificate,
    openssl_configuration,
    run,
    run_openssl,
)

NAME = "home-pc.local"
ADDRESS = "192.168.1.10"
FILES = ["certificate.json", "root.crt", "server.crt", "server.key"]


class RootKeyKeeper:
    """Runs openssl like the tool, and keeps a copy of the root's key, which the tool itself deletes."""

    def __init__(self) -> None:
        self.key = b""
        self.place = Path()

    def __call__(self, arguments: Sequence[str]) -> str:
        output = run_openssl(arguments)
        if arguments[0] == "req" and "root" in arguments:
            self.place = Path(arguments[list(arguments).index("-keyout") + 1])
            self.key = self.place.read_bytes()
        return output


def text_of(certificate: Path, *extensions: str) -> str:
    return run_openssl(["x509", "-in", str(certificate), "-noout", "-subject", "-dates", "-ext", ",".join(extensions)])


def handshake(folder: Path, name: str) -> None:
    """Opens TLS in memory between a server with the certificate in `folder` and a client that trusts only its root and
    asks for `name`. Raises ssl.SSLCertVerificationError when the client refuses."""
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(folder / "server.crt", folder / "server.key")
    client_context = ssl.create_default_context(cafile=str(folder / "root.crt"))
    to_server, to_client = ssl.MemoryBIO(), ssl.MemoryBIO()
    client = client_context.wrap_bio(to_client, to_server, server_hostname=name)
    server = server_context.wrap_bio(to_server, to_client, server_side=True)
    # Each side stops with SSLWantReadError until the other has written its part.
    waiting = [client, server]
    for _ in range(10):
        for side in list(waiting):
            try:
                side.do_handshake()
                waiting.remove(side)
            except ssl.SSLWantReadError:
                pass
        if not waiting:
            return
    raise AssertionError("the handshake did not end")


@pytest.mark.parametrize(("address", "other"), [(NAME, "bank.example"), (ADDRESS, "192.168.1.11")])
def test_a_client_that_trusts_the_root_accepts_the_address_and_no_other(
    tmp_path: Path, address: str, other: str
) -> None:
    folder = tmp_path / "lan-tls"
    certificate = make_certificate(folder, address)
    assert certificate.address == address
    assert certificate == read_lan_certificate(folder)
    handshake(folder, address)
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake(folder, other)


@pytest.mark.parametrize(
    ("address", "forged"),
    [
        (NAME, "DNS:bank.example"),
        (NAME, "DNS:local"),
        (NAME, f"IP:{ADDRESS}"),
        (NAME, "IP:::1"),
        (ADDRESS, "IP:192.168.1.11"),
        (ADDRESS, "DNS:bank.example"),
        (ADDRESS, "IP:::1"),
    ],
)
def test_the_root_cannot_vouch_for_another_name_even_with_its_key(tmp_path: Path, address: str, forged: str) -> None:
    folder = tmp_path / "lan-tls"
    keeper = RootKeyKeeper()
    make_certificate(folder, address, keeper)
    own_name = f"IP:{address}" if address == ADDRESS else f"DNS:{address}"

    def verify_signed_for(name: str) -> None:
        configuration = tmp_path / "forged.cnf"
        text = openssl_configuration(address)
        assert f"subjectAltName = {own_name}\n" in text
        configuration.write_text(text.replace(f"subjectAltName = {own_name}", f"subjectAltName = {name}"))
        (tmp_path / "root.key").write_bytes(keeper.key)
        signer = ["-CA", str(folder / "root.crt"), "-CAkey", str(tmp_path / "root.key")]
        request = ["req", "-x509", "-config", str(configuration), "-extensions", "server", "-subj", "/CN=Forged"]
        files = ["-keyout", str(tmp_path / "forged.key"), "-out", str(tmp_path / "forged.crt")]
        run_openssl([*request, *signer, "-newkey", "rsa:2048", "-noenc", "-days", "5", *files])
        run_openssl(["verify", "-CAfile", str(folder / "root.crt"), str(tmp_path / "forged.crt")])

    # The same signature for the right name passes, so what refuses the forged one is its name.
    verify_signed_for(own_name)
    with pytest.raises(CertificateToolError, match="verify"):
        verify_signed_for(forged)


def test_the_certificates_have_what_an_iphone_asks_for(tmp_path: Path) -> None:
    # https://support.apple.com/en-us/103769
    folder = tmp_path / "lan-tls"
    certificate = make_certificate(folder, NAME)
    root = text_of(folder / "root.crt", "basicConstraints", "keyUsage", "nameConstraints")
    assert "CA:TRUE" in root
    assert "Name Constraints: critical" in root
    assert datetime.now(UTC).strftime("Lyrveil %Y-") in root
    server = text_of(folder / "server.crt", "basicConstraints", "extendedKeyUsage", "subjectAltName")
    assert "CA:FALSE" in server
    assert "TLS Web Server Authentication" in server
    assert f"DNS:{NAME}" in server
    details = run_openssl(["x509", "-in", str(folder / "server.crt"), "-noout", "-text"])
    assert "Public-Key: (2048 bit)" in details
    assert "sha256WithRSAEncryption" in details
    lasts = certificate.expires_at - datetime.now(UTC)
    assert timedelta(days=819) < lasts <= timedelta(days=825)
    assert certificate_state(certificate, NAME, datetime.now(UTC)) == "ready"


def test_the_fingerprint_is_the_one_openssl_gives(tmp_path: Path) -> None:
    folder = tmp_path / "lan-tls"
    certificate = make_certificate(folder, ADDRESS)
    shown = run_openssl(["x509", "-in", str(folder / "root.crt"), "-noout", "-fingerprint", "-sha256"])
    assert shown.strip().endswith("=" + certificate.fingerprint)


def test_the_key_of_the_root_is_gone_and_the_other_is_private(tmp_path: Path) -> None:
    folder = tmp_path / "lan-tls"
    keeper = RootKeyKeeper()
    make_certificate(folder, NAME, keeper)
    assert b"PRIVATE KEY" in keeper.key
    assert not keeper.place.parent.exists()
    assert sorted(path.name for path in folder.iterdir()) == FILES
    assert [path.name for path in tmp_path.iterdir()] == ["lan-tls"]
    assert (folder / "server.key").read_bytes() != keeper.key
    assert (folder / "server.key").stat().st_mode & 0o777 == 0o600
    assert folder.stat().st_mode & 0o777 == 0o700


def test_a_new_certificate_takes_the_place_of_the_old_one(tmp_path: Path) -> None:
    folder = tmp_path / "lan-tls"
    # What a cut run and an empty folder leave.
    folder.mkdir()
    (tmp_path / "lan-tls.new").mkdir()
    (tmp_path / "lan-tls.new" / "server.key").write_text("half")
    first = make_certificate(folder, NAME)
    second = make_certificate(folder, ADDRESS)
    assert second.fingerprint != first.fingerprint
    assert read_lan_certificate(folder) == second
    assert [path.name for path in tmp_path.iterdir()] == ["lan-tls"]


@pytest.mark.parametrize("failing_call", [1, 2, 3, 4])
def test_a_failed_run_leaves_the_old_certificate_as_it_was(tmp_path: Path, failing_call: int) -> None:
    folder = tmp_path / "lan-tls"
    make_certificate(folder, NAME)
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    calls = 0

    def failing(arguments: Sequence[str]) -> str:
        nonlocal calls
        calls += 1
        if calls == failing_call:
            raise CertificateToolError("openssl failed")
        return run_openssl(arguments)

    with pytest.raises(CertificateToolError):
        make_certificate(folder, ADDRESS, failing)
    assert calls == failing_call
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before
    assert [path.name for path in tmp_path.iterdir()] == ["lan-tls"]


def test_a_cut_move_gives_the_old_certificate_its_place_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "lan-tls"
    first = make_certificate(folder, NAME)
    rename = Path.rename

    def refuse_the_new_one(self: Path, target: Path) -> Path:
        if self.name == "lan-tls.new":
            raise PermissionError(13, "Permission denied")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", refuse_the_new_one)
    with pytest.raises(CertificateToolError, match="Permission denied"):
        make_certificate(folder, ADDRESS)
    assert read_lan_certificate(folder) == first


def test_the_command_prints_the_state_as_one_line_of_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "lan-tls"
    assert run(["show", NAME], folder) == EXIT_OK
    nothing = {"state": "missing", "address": None, "fingerprint": None, "expires_at": None}
    assert json.loads(capsys.readouterr().out) == nothing
    assert run(["make", NAME.upper()], folder) == EXIT_OK
    made = json.loads(capsys.readouterr().out)
    assert (made["state"], made["address"]) == ("ready", NAME)
    assert run(["show", NAME], folder) == EXIT_OK
    assert json.loads(capsys.readouterr().out) == made
    assert run(["show", ADDRESS], folder) == EXIT_OK
    assert json.loads(capsys.readouterr().out) == {**made, "state": "wrong_address"}


@pytest.mark.parametrize(
    "arguments",
    [[], ["make"], ["renew", NAME], ["make", "phone_lan"], ["make", "localhost"], ["make", f"{NAME}\npermitted;DNS=x"]],
)
def test_a_wrong_command_or_address_makes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], arguments: list[str]
) -> None:
    folder = tmp_path / "lan-tls"
    assert run(arguments, folder) == EXIT_FAILURE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("FAILURE  ")
    assert not folder.exists()


def test_a_failure_of_openssl_is_one_line_without_the_command(tmp_path: Path) -> None:
    with pytest.raises(CertificateToolError, match=r"^openssl x509 failed: "):
        run_openssl(["x509", "-in", str(tmp_path / "missing.crt"), "-noout"])


def test_a_missing_openssl_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_program(*_arguments: object, **_options: object) -> None:
        raise FileNotFoundError("openssl")

    monkeypatch.setattr(subprocess, "run", no_program)
    with pytest.raises(CertificateToolError, match="could not run: FileNotFoundError"):
        run_openssl(["version"])
