"""The certificate of HTTPS on the home network (ADR 0093): where its files are, what they say and whether they serve.

Standard library only, because the one-off container that makes the certificate reads it too.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

# The folder of the data volume that the HTTPS service reads (docs/operations.md, Data layout).
DEFAULT_CERTIFICATE_FOLDER = Path("/data/lan-tls")
ROOT_FILE = "root.crt"  # What a phone installs. Public.
SERVER_CERTIFICATE_FILE = "server.crt"
SERVER_KEY_FILE = "server.key"  # The only secret, readable by the services' user alone.
SUMMARY_FILE = "certificate.json"
# How long before the end the app and the scripts start to say that a new certificate is needed.
EXPIRY_NOTICE = timedelta(days=30)

# `missing`: no certificate, or one that cannot be read. `wrong_address`: made for another LAN address. `expiring`: it
# still works, for EXPIRY_NOTICE at most. Only `ready` and `expiring` serve a phone.
CertificateState = Literal["missing", "wrong_address", "expired", "expiring", "ready"]


@dataclass(frozen=True)
class LanCertificate:
    """What `certificate.json` says: the LAN address the certificate names, the SHA-256 fingerprint of the root that
    the phone installs, as `AB:CD:...`, and the moment both certificates stop being valid."""

    address: str
    fingerprint: str
    expires_at: datetime


def read_lan_certificate(folder: Path) -> LanCertificate | None:
    """Reads the summary in `folder`. Returns None when it is missing or damaged, or a file beside it is missing."""
    try:
        summary = json.loads((folder / SUMMARY_FILE).read_text(encoding="utf-8"))
        certificate = LanCertificate(
            address=str(summary["address"]),
            fingerprint=str(summary["fingerprint"]),
            expires_at=datetime.fromisoformat(summary["expires_at"]).astimezone(UTC),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None
    complete = all((folder / name).is_file() for name in (ROOT_FILE, SERVER_CERTIFICATE_FILE, SERVER_KEY_FILE))
    return certificate if complete else None


def certificate_state(certificate: LanCertificate | None, address: str, now: datetime) -> CertificateState:
    """Tells whether `certificate` serves the LAN address `address` at the aware moment `now`."""
    if certificate is None:
        return "missing"
    if certificate.address != address.lower():
        return "wrong_address"
    if now >= certificate.expires_at:
        return "expired"
    return "expiring" if now >= certificate.expires_at - EXPIRY_NOTICE else "ready"
