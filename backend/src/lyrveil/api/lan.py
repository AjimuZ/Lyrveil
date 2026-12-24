"""Home network routes of docs/api.md (Home network): the state of HTTPS and the certificate a phone installs.

Not in the committed OpenAPI document yet, for the reason given in lyrveil.api.conversations. The pairing link of the
same prefix is answered before any route, by lyrveil.api.security.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from lyrveil.domain.errors import NotFoundError
from lyrveil.lan_certificate import ROOT_FILE, CertificateState, certificate_state, read_lan_certificate
from lyrveil.settings import Settings

router = APIRouter(prefix="/lan", tags=["lan"], include_in_schema=False)

# The type phones take as a certificate to install.
_CERTIFICATE_TYPE = "application/x-x509-ca-cert"
_CERTIFICATE_NAME = "lyrveil.crt"


class LanStatus(BaseModel):
    """HTTPS on the home network as the settings and the certificate files say it. Whether the HTTPS service runs is
    not known here.

    `https` is `off` without LYRVEIL_HTTPS_PORT, else the state of the certificate. `http_url` is null while LAN access
    is off, `https_url` while HTTPS is off. `fingerprint` and `expires_at` are null while HTTPS is off or the
    certificate is missing.
    """

    https: Literal["off"] | CertificateState
    http_url: str | None
    https_url: str | None
    fingerprint: str | None
    expires_at: datetime | None


@router.get("")
def read_lan_status(request: Request) -> LanStatus:
    """Returns the state of HTTPS on the home network. Like every other route it answers this computer and paired
    devices only. A plain `def`, so FastAPI reads the files in its thread pool."""
    settings: Settings = request.app.state.settings
    folder: Path = request.app.state.lan_certificate_folder
    http_url = None if settings.lan_host is None else f"http://{settings.lan_host}"
    if settings.lan_address is None or settings.lan_https_host is None:
        return LanStatus(https="off", http_url=http_url, https_url=None, fingerprint=None, expires_at=None)
    certificate = read_lan_certificate(folder)
    return LanStatus(
        https=certificate_state(certificate, settings.lan_address, datetime.now(UTC)),
        http_url=http_url,
        https_url=f"https://{settings.lan_https_host}",
        fingerprint=None if certificate is None else certificate.fingerprint,
        expires_at=None if certificate is None else certificate.expires_at,
    )


@router.get("/certificate")
def read_lan_certificate_file(request: Request) -> Response:
    """Serves the root certificate that a phone installs, also to a device that is not paired yet: it holds no secret.
    Answers 404 `NOT_FOUND` while HTTPS is off or no certificate was made."""
    settings: Settings = request.app.state.settings
    folder: Path = request.app.state.lan_certificate_folder
    if settings.lan_https_host is None or read_lan_certificate(folder) is None:
        raise NotFoundError("Il certificato per il telefono non è stato ancora creato.")
    return Response(
        (folder / ROOT_FILE).read_bytes(),
        media_type=_CERTIFICATE_TYPE,
        # A new certificate replaces the old one under the same address, so no copy may be kept.
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="{_CERTIFICATE_NAME}"',
        },
    )
