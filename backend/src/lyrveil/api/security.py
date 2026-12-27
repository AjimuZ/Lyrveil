"""Local-only controls of docs/security.md: refuses a foreign Host or Origin, and sets the security headers."""

import hashlib
import hmac
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from lyrveil.domain.errors import DomainError
from lyrveil.logs import get_logger

PROBLEM_MEDIA_TYPE = "application/problem+json"
# Methods that change nothing. A browser may send them cross-site, but the absence of CORS headers keeps the answer
# from the page, so they need no Origin check.
SAFE_METHODS = frozenset({"GET", "HEAD"})
# Close code "policy violation", used when the server cannot send an HTTP answer to a refused WebSocket handshake.
# Uvicorn then answers the handshake with 403.
WS_POLICY_VIOLATION = 1008
# The ASGI extension that lets an application answer a WebSocket handshake with an ordinary HTTP response.
WS_DENIAL_EXTENSION = "websocket.http.response"
# Messages that start a response. A header added here reaches the client on every answer, a refusal included.
RESPONSE_START_TYPES = frozenset({"http.response.start", "websocket.http.response.start", "websocket.accept"})

# The pairing link of ADR 0053 is `LAN_PAIR_PATH` followed by the LAN key; it sets the pairing cookie and opens the app.
LAN_PAIR_PATH = "/api/v1/lan/pair/"
LAN_COOKIE = "lyrveil_lan"
# Over HTTPS (ADR 0093). A browser takes a `__Host-` cookie only from a secure page, with `Secure` and for this exact
# host, so a page or a device on plain HTTP cannot plant one.
LAN_HTTPS_COOKIE = "__Host-lyrveil_lan"
# The certificate a phone installs (ADR 0093). It holds no secret, and the phone needs it before it can pair over HTTPS.
LAN_CERTIFICATE_PATH = "/api/v1/lan/certificate"
# A paired device stays paired for a year, or until the key changes.
LAN_COOKIE_MAX_AGE = 365 * 24 * 3600

logger = get_logger(__name__)


@dataclass(frozen=True)
class LanSite:
    """One address of the app on the home network: its Host, its scheme, and the cookie that pairs a device there."""

    host: str
    secure: bool

    @property
    def origin(self) -> str:
        return f"{'https' if self.secure else 'http'}://{self.host}"

    @property
    def cookie(self) -> str:
        return LAN_HTTPS_COOKIE if self.secure else LAN_COOKIE


@dataclass(frozen=True)
class LanAccess:
    """Access from the home network (ADR 0053): requests to a LAN address pass only with the pairing cookie.

    `host` is `<lan address>:<port>`, the address over HTTP, and `https_host` the one over HTTPS, or None when HTTPS is
    off (ADR 0093). The two hosts differ, so the Host of a request tells which one it came to. `key` is the 64-hex LAN
    key of `.env`. The cookie holds an HMAC of the key, never the key itself, so a cookie read from a device cannot be
    turned into a pairing link.
    """

    host: str
    key: str
    https_host: str | None = None

    def site(self, host: str) -> LanSite | None:
        """The LAN address that a lowercase Host names, or None when it names neither."""
        if host == self.host.lower():
            return LanSite(host, secure=False)
        if self.https_host is not None and host == self.https_host.lower():
            return LanSite(host, secure=True)
        return None

    @property
    def cookie_value(self) -> str:
        return hmac.new(self.key.encode(), b"lyrveil-lan-cookie", hashlib.sha256).hexdigest()

    def paired(self, site: LanSite, headers: Headers) -> bool:
        """True when the request carries the pairing cookie of `site`, made with the current key."""
        for part in headers.get("cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            # Bytes: compare_digest raises for a str with other characters than ASCII, and any device can send one.
            if name == site.cookie and hmac.compare_digest(value.encode(), self.cookie_value.encode()):
                return True
        return False

    def pairing_answer(self, site: LanSite, path: str) -> RedirectResponse | None:
        """Answers a pairing link opened on `site`: a redirect to the app that sets its cookie, or None when the key
        is wrong."""
        if not hmac.compare_digest(path.removeprefix(LAN_PAIR_PATH).encode(), self.key.encode()):
            return None
        answer = RedirectResponse("/", status_code=303)
        answer.set_cookie(
            site.cookie,
            self.cookie_value,
            max_age=LAN_COOKIE_MAX_AGE,
            httponly=True,
            samesite="strict",
            path="/",
            secure=site.secure,
        )
        return answer


def documented_headers(http_port: int) -> dict[str, str]:
    """Returns the headers of docs/security.md (HTTP headers), with the WebSocket origins on `http_port`.

    nginx.conf sets the same list with the default port; the backend sets it too, so a response is covered even when
    it does not pass through nginx.
    """
    connect = f"'self' ws://localhost:{http_port} ws://127.0.0.1:{http_port}"
    return {
        "Content-Security-Policy": (
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; "
            f"media-src 'self' blob:; font-src 'self'; connect-src {connect}; manifest-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'"
        ),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cross-Origin-Resource-Policy": "same-origin",
        "Permissions-Policy": "camera=(), microphone=(self), geolocation=()",
    }


def problem_response(
    status: int, code: str, title: str, detail: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    """Returns an `application/problem+json` answer in the error format of docs/api.md (Errors)."""
    slug = code.lower().replace("_", "-")
    body = {
        "type": f"https://lyrveil.invalid/errors/{slug}",
        "title": title,
        "status": status,
        "code": code,
        "detail": detail,
    }
    return JSONResponse(body, status_code=status, media_type=PROBLEM_MEDIA_TYPE, headers=headers)


def forbidden_origin() -> JSONResponse:
    """Returns the 403 `FORBIDDEN_ORIGIN` answer. It never echoes the refused value."""
    return problem_response(
        403, "FORBIDDEN_ORIGIN", "Origine non consentita", "La richiesta non proviene dall'app locale."
    )


class LocalOnlyMiddleware:
    """Refuses HTTP requests and WebSocket handshakes that do not come from the local app.

    A request passes only when its Host is one of `hosts`, compared without case. A WebSocket handshake, and an HTTP
    request whose method is not GET or HEAD, must also carry an Origin in `origins` when it carries one at all: browsers
    always send it on those, while command-line clients usually do not. A refusal answers 403 `FORBIDDEN_ORIGIN` before
    the application sees the request, and logs which check failed without the refused value. A refused handshake gets
    the same HTTP answer through the WebSocket denial extension, or a close with code 1008 when the server lacks it.
    Lifespan and other scopes pass untouched.

    With `lan`, its one or two addresses are accepted too, each only with its own origin and only from a paired device:
    a request without the pairing cookie of that address is refused with the same 403 and the event "lan_not_paired".
    A GET of the pairing link with the right key is answered here, before any route, with the cookie and a redirect to
    the app. While HTTPS is on, a GET of the certificate passes without the cookie, because a phone needs the
    certificate before it can open the address where it pairs (ADR 0093).
    """

    def __init__(
        self, app: ASGIApp, hosts: Iterable[str], origins: Iterable[str], lan: LanAccess | None = None
    ) -> None:
        self.app = app
        self.lan = lan
        self.hosts = frozenset(host.lower() for host in hosts)
        self.origins = frozenset(origin.lower() for origin in origins)

    def refusal(self, scope: Scope) -> str | None:
        """Returns the log event of the failed check, "host_refused", "origin_refused" or "lan_not_paired", or None
        to let it pass."""
        headers = Headers(scope=scope)
        host = headers.get("host", "").lower()
        site = None if self.lan is None else self.lan.site(host)
        if site is None and host not in self.hosts:
            return "host_refused"
        origins = self.origins if site is None else frozenset({site.origin})
        origin = headers.get("origin")
        checked = scope["type"] == "websocket" or scope["method"] not in SAFE_METHODS
        if checked and origin is not None and origin.lower() not in origins:
            return "origin_refused"
        if self.lan is None or site is None or self.lan.paired(site, headers) or self._open_to_all(scope):
            return None
        return "lan_not_paired"

    def _open_to_all(self, scope: Scope) -> bool:
        """True for the one request a device may send before it is paired: the GET of the certificate."""
        return (
            self.lan is not None
            and self.lan.https_host is not None
            and scope["type"] == "http"
            and scope["method"] == "GET"
            and scope["path"] == LAN_CERTIFICATE_PATH
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        if self.lan is not None and scope["type"] == "http" and scope["path"].startswith(LAN_PAIR_PATH):
            await self._pair(scope, receive, send)
            return
        event = self.refusal(scope)
        if event is None:
            await self.app(scope, receive, send)
            return
        logger.warning(event, error_code="FORBIDDEN_ORIGIN")
        if scope["type"] == "websocket" and WS_DENIAL_EXTENSION not in scope.get("extensions", {}):
            await send({"type": "websocket.close", "code": WS_POLICY_VIOLATION, "reason": ""})
            return
        # On a WebSocket scope Starlette sends the response as "websocket.http.response.*" messages.
        await forbidden_origin()(scope, receive, send)

    async def _pair(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answers the pairing link, only as a GET on a LAN address; the key never reaches a log line."""
        assert self.lan is not None
        site = self.lan.site(Headers(scope=scope).get("host", "").lower())
        answer = None if site is None or scope["method"] != "GET" else self.lan.pairing_answer(site, scope["path"])
        if answer is None:
            logger.warning("lan_pairing_refused", error_code="FORBIDDEN_ORIGIN")
            await forbidden_origin()(scope, receive, send)
            return
        logger.info("lan_device_paired")
        await answer(scope, receive, send)


class SecurityHeadersMiddleware:
    """Sets `headers` on every HTTP response and on every WebSocket handshake answer, accepted or refused.

    A value set by a route for one of these names is replaced, so the documented value always wins.
    """

    def __init__(self, app: ASGIApp, headers: Mapping[str, str]) -> None:
        self.app = app
        self.headers = dict(headers)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] in RESPONSE_START_TYPES:
                message.setdefault("headers", [])
                response_headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    response_headers[name] = value
            await send(message)

        await self.app(scope, receive, send_with_headers)


async def domain_error_handler(_request: Request, error: Exception) -> JSONResponse:
    """Answers a DomainError a service raised with its own status, code and Italian detail as problem+json."""
    assert isinstance(error, DomainError)
    titles = {
        "NOT_FOUND": "Non trovato",
        "CONFLICT": "Operazione non consentita",
        "VALIDATION_ERROR": "Dati non validi",
        "PAYLOAD_TOO_LARGE": "Contenuto troppo grande",
        "UNSUPPORTED_MEDIA": "Formato non supportato",
        "IMPORT_INVALID": "File del personaggio non valido",
        "CHARACTER_CARD": "Character card di un'altra app",
        "CONTENT_POLICY_BLOCKED": "Contenuto non consentito",
        "REAL_PERSON_REFUSED": "Somiglianza non consentita",
        "LOOK_PICTURE_REFUSED": "Immagine non utilizzabile",
        "LOOK_MODEL_MISSING": "Modello non scaricato",
        "LOOK_UNAVAILABLE": "Lettura non disponibile",
    }
    return problem_response(error.status, error.code, titles.get(error.code, "Richiesta rifiutata"), error.detail)


def internal_error_handler(headers: Mapping[str, str]) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    """Returns the handler of unexpected exceptions: a generic 500 `INTERNAL` answer that carries `headers`.

    Starlette runs it outside the middleware stack, which is why it sets the headers itself. The exception is still
    raised afterwards, so the server logs it; nothing of it reaches the answer.
    """

    async def handle(_request: Request, _error: Exception) -> JSONResponse:
        return problem_response(
            500, "INTERNAL", "Errore interno", "Si è verificato un errore imprevisto.", headers=dict(headers)
        )

    return handle
