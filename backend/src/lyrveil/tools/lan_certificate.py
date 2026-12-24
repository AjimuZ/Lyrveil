"""Makes the HTTPS certificate of the home network, and tells the state of the one that is there (ADR 0093).

`scripts\\lyrveil.cmd phone` runs `python -m lyrveil.tools.lan_certificate make <address>` in a one-off container with
no network, a `/tmp` in memory and the data volume at /data (docs/operations.md); `show <address>` only reads. Both
print a line of JSON on standard output: `state` for that address, as in lyrveil.lan_certificate, and `address`,
`fingerprint` and `expires_at` of the certificate, null when it is missing.

`make` writes a root certificate, the one a phone installs, and a server certificate signed by it, with the `openssl`
of the image. The root's key lives only in `/tmp` and is deleted before the command ends, so nothing else can be
signed with it.

Exit statuses (docs/operations.md, Scripts): 0 done, 1 refused or failed, with a FAILURE line on standard error. A
failed `make` leaves the certificate that was there as it was.
"""

import argparse
import hashlib
import json
import shutil
import ssl
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from ipaddress import AddressValueError, IPv4Address
from pathlib import Path
from typing import NoReturn

from lyrveil.lan_certificate import (
    DEFAULT_CERTIFICATE_FOLDER,
    ROOT_FILE,
    SERVER_CERTIFICATE_FILE,
    SERVER_KEY_FILE,
    SUMMARY_FILE,
    LanCertificate,
    certificate_state,
    read_lan_certificate,
)
from lyrveil.settings import parse_lan_address

EXIT_OK = 0
EXIT_FAILURE = 1

# Apple refuses a server certificate valid for more than 825 days (https://support.apple.com/en-us/103769).
VALID_DAYS = 820
KEY_BITS = 2048
OPENSSL_TIMEOUT_SECONDS = 120

# Runs `openssl` with the given arguments and returns what it printed. Raises CertificateToolError when it fails.
OpenSsl = Callable[[Sequence[str]], str]


class CertificateToolError(Exception):
    """A refusal or a failure, reported on standard error."""


def run_openssl(arguments: Sequence[str]) -> str:
    """Runs the image's `openssl`. Its last error line becomes the message; it never holds a key."""
    try:
        done = subprocess.run(
            ["openssl", *arguments], capture_output=True, text=True, timeout=OPENSSL_TIMEOUT_SECONDS, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CertificateToolError(f"openssl {arguments[0]} could not run: {type(error).__name__}") from error
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines() or ["no message"]
        raise CertificateToolError(f"openssl {arguments[0]} failed: {lines[-1]}")
    return done.stdout


def _is_ip(address: str) -> bool:
    try:
        IPv4Address(address)
    except AddressValueError:
        return False
    return True


def openssl_configuration(address: str) -> str:
    """Returns the openssl configuration of the two certificates for `address`, already checked by parse_lan_address.

    The root allows server certificates for this address only. For a name it excludes every IP address. For an IP
    address it permits, among names, only `invalid`, which nobody can have (RFC 6761): an empty excluded name would say
    the same, but Apple's code does not match it, so an iPhone would take any name.
    """
    if _is_ip(address):
        alternative_name = f"IP:{address}"
        limits = [f"permitted;IP.1 = {address}/255.255.255.255", "permitted;DNS.1 = invalid"]
    else:
        alternative_name = f"DNS:{address}"
        every_ipv6 = ":".join(["0"] * 8)
        limits = [
            f"permitted;DNS.1 = {address}",
            "excluded;IP.1 = 0.0.0.0/0.0.0.0",
            f"excluded;IP.2 = {every_ipv6}/{every_ipv6}",
        ]
    lines = [
        "[req]",
        "distinguished_name = name",
        "[name]",
        "[root]",
        "basicConstraints = critical, CA:TRUE, pathlen:0",
        "keyUsage = critical, keyCertSign",
        "subjectKeyIdentifier = hash",
        "nameConstraints = critical, @limits",
        "[limits]",
        *limits,
        "[server]",
        "basicConstraints = critical, CA:FALSE",
        "keyUsage = critical, digitalSignature, keyEncipherment",
        "extendedKeyUsage = serverAuth",
        "subjectKeyIdentifier = hash",
        "authorityKeyIdentifier = keyid",
        f"subjectAltName = {alternative_name}",
    ]
    return "\n".join(lines) + "\n"


def _write_files(folder: Path, address: str, today: str, openssl: OpenSsl) -> None:
    """Writes the four files of a new certificate for `address` in the empty `folder`, and verifies them as a phone
    would. The root's key exists only inside this function."""
    root = folder / ROOT_FILE
    server = folder / SERVER_CERTIFICATE_FILE
    server_key = folder / SERVER_KEY_FILE
    with tempfile.TemporaryDirectory(prefix="lyrveil-root-") as private:
        configuration = Path(private) / "openssl.cnf"
        configuration.write_text(openssl_configuration(address), encoding="ascii")
        root_key = Path(private) / "root.key"
        request = ["req", "-x509", "-config", str(configuration), "-newkey", f"rsa:{KEY_BITS}", "-noenc", "-sha256"]
        request += ["-days", str(VALID_DAYS)]
        # The day tells an old certificate from a new one in the phone's list.
        subject = ["-extensions", "root", "-subj", f"/CN=Lyrveil {today}"]
        openssl([*request, *subject, "-keyout", str(root_key), "-out", str(root)])
        subject = ["-extensions", "server", "-subj", "/CN=Lyrveil", "-CA", str(root), "-CAkey", str(root_key)]
        openssl([*request, *subject, "-keyout", str(server_key), "-out", str(server)])
    server_key.chmod(0o600)
    name_check = ["-verify_ip" if _is_ip(address) else "-verify_hostname", address]
    trust = ["-no-CApath", "-no-CAstore", "-CAfile", str(root)]
    openssl(["verify", "-x509_strict", "-purpose", "sslserver", *trust, *name_check, str(server)])
    # The root is the older of the two, so its end is the end of both.
    end = openssl(["x509", "-in", str(root), "-noout", "-enddate"]).strip().removeprefix("notAfter=")
    summary = {
        "address": address,
        "fingerprint": _fingerprint(root.read_text(encoding="ascii")),
        "expires_at": datetime.fromtimestamp(ssl.cert_time_to_seconds(end), UTC).isoformat(),
    }
    (folder / SUMMARY_FILE).write_text(json.dumps(summary), encoding="utf-8")


def _fingerprint(pem: str) -> str:
    """The SHA-256 of a certificate as phones and browsers show it: `AB:CD:...`."""
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).digest().hex(":").upper()


def make_certificate(folder: Path, address: str, openssl: OpenSsl = run_openssl) -> LanCertificate:
    """Makes a certificate for `address` and puts it at `folder`, in place of the one that is there.

    The files are written beside `folder` and take its name only when they are complete and verified. Raises
    CertificateToolError when the address is refused, `openssl` fails or the volume cannot be written; `folder` is then
    as it was.
    """
    try:
        address = parse_lan_address(address)
    except ValueError as error:
        raise CertificateToolError(f"the address {error}.") from None
    fresh = folder.with_name(f"{folder.name}.new")
    previous = folder.with_name(f"{folder.name}.old")
    try:
        # Left by a run that was cut.
        shutil.rmtree(fresh, ignore_errors=True)
        fresh.mkdir(mode=0o700)
        try:
            _write_files(fresh, address, datetime.now(UTC).date().isoformat(), openssl)
            made = read_lan_certificate(fresh)
            if made is None:
                raise CertificateToolError("the certificate was written but cannot be read back.")
            _replace(folder, fresh, previous)
        finally:
            shutil.rmtree(fresh, ignore_errors=True)
    except OSError as error:
        raise CertificateToolError(f"the certificate could not be written: {error.strerror or error}") from error
    return made


def _replace(folder: Path, fresh: Path, previous: Path) -> None:
    """Gives `fresh` the name `folder`. When that fails, the old folder gets its name back."""
    shutil.rmtree(previous, ignore_errors=True)
    if folder.exists():
        folder.rename(previous)
    try:
        fresh.rename(folder)
    except OSError:
        if previous.exists():
            previous.rename(folder)
        raise
    shutil.rmtree(previous, ignore_errors=True)


def report(certificate: LanCertificate | None, address: str, now: datetime) -> str:
    """The line of JSON that the scripts read."""
    return json.dumps(
        {
            "state": certificate_state(certificate, address, now),
            "address": None if certificate is None else certificate.address,
            "fingerprint": None if certificate is None else certificate.fingerprint,
            "expires_at": None if certificate is None else certificate.expires_at.isoformat(),
        }
    )


class _Parser(argparse.ArgumentParser):
    # argparse exits with 2 on a usage error, which docs/operations.md reserves for a failed preflight.
    def error(self, message: str) -> NoReturn:
        raise CertificateToolError(f"{self.prog}: {message}")


def run(argv: Sequence[str], folder: Path) -> int:
    """Runs the command in `argv` on the certificate at `folder` and returns the exit status."""
    parser = _Parser(prog="lyrveil.tools.lan_certificate", description="The HTTPS certificate of the home network.")
    parser.add_argument("command", choices=("make", "show"))
    parser.add_argument("address")
    try:
        arguments = parser.parse_args(list(argv))
        if arguments.command == "make":
            certificate: LanCertificate | None = make_certificate(folder, arguments.address)
        else:
            certificate = read_lan_certificate(folder)
    except CertificateToolError as error:
        print(f"FAILURE  {error}", file=sys.stderr, flush=True)
        return EXIT_FAILURE
    print(report(certificate, arguments.address, datetime.now(UTC)), flush=True)
    return EXIT_OK


def main() -> int:
    """Runs the command of the process arguments on /data/lan-tls."""
    return run(sys.argv[1:], DEFAULT_CERTIFICATE_FOLDER)


if __name__ == "__main__":
    sys.exit(main())
