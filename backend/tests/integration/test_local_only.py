"""T-SEC-01 and the backend half of T-SEC-02: Host and Origin checks on REST and WebSocket, and security headers."""

from collections.abc import Mapping
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.testclient import WebSocketDenialResponse

from lyrveil.main import create_app
from lyrveil.settings import Settings

APP_URL = "http://localhost:4200"
# websocket_connect resolves a relative path against ws://testserver, whatever base_url says, so sockets use full URLs.
APP_SOCKET = "ws://localhost:4200/ws"
LIVE = "/api/v1/health/live"
FOREIGN_ORIGIN = "http://evil.example"
DOCUMENTED = {
    "content-security-policy": (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; "
        "media-src 'self' blob:; font-src 'self'; connect-src 'self' ws://localhost:4200 ws://127.0.0.1:4200; "
        "manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'"
    ),
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
    "permissions-policy": "camera=(), microphone=(self), geolocation=()",
}


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings, engine=None, control_probe=lambda: False)


def assert_documented_headers(headers: Mapping[str, str]) -> None:
    assert {name: headers.get(name) for name in DOCUMENTED} == DOCUMENTED
    # No CORS: another origin can never read an answer.
    assert headers.get("access-control-allow-origin") is None


def assert_forbidden_origin(status: int, content_type: str | None, body: dict[str, object]) -> None:
    assert status == 403
    assert content_type == "application/problem+json"
    assert body["code"] == "FORBIDDEN_ORIGIN"
    assert body["status"] == 403


@pytest.mark.parametrize("url", ["http://localhost:4200", "http://127.0.0.1:4200", "http://LOCALHOST:4200"])
def test_the_local_hosts_reach_the_api(app: FastAPI, url: str) -> None:
    assert TestClient(app, base_url=url).get(LIVE).status_code == 200


def test_the_health_check_of_the_container_is_accepted(app: FastAPI) -> None:
    assert TestClient(app, base_url="http://127.0.0.1:8000").get(LIVE).status_code == 200


@pytest.mark.parametrize(
    "url",
    [
        "http://evil.example:4200",  # DNS rebinding: the page's own name, resolved to 127.0.0.1
        "http://localhost:4201",
        "http://localhost",
        "http://192.168.1.10:4200",  # a LAN address, while LAN access (ADR 0053) is off
        "http://localhost:8000",
        "http://testserver",
    ],
)
def test_a_wrong_host_is_refused_on_rest(app: FastAPI, url: str) -> None:
    response = TestClient(app, base_url=url).get(LIVE)
    assert_forbidden_origin(response.status_code, response.headers.get("content-type"), response.json())
    assert_documented_headers(response.headers)


@pytest.mark.parametrize("url", ["ws://evil.example:4200/ws", "ws://localhost:4201/ws", "ws://testserver/ws"])
def test_a_wrong_host_is_refused_on_the_websocket_handshake(app: FastAPI, url: str) -> None:
    client = TestClient(app)
    with pytest.raises(WebSocketDenialResponse) as refused, client.websocket_connect(url):
        pass
    answer = refused.value
    assert_forbidden_origin(answer.status_code, answer.headers.get("content-type"), answer.json())
    assert_documented_headers(answer.headers)


@pytest.mark.parametrize("origin", [FOREIGN_ORIGIN, "null", "http://localhost:4201", "https://localhost:4200"])
def test_a_wrong_origin_is_refused_on_a_rest_write(app: FastAPI, origin: str) -> None:
    response = TestClient(app, base_url=APP_URL).post(LIVE, headers={"Origin": origin}, json={})
    assert_forbidden_origin(response.status_code, response.headers.get("content-type"), response.json())
    assert_documented_headers(response.headers)


@pytest.mark.parametrize("origin", [FOREIGN_ORIGIN, "null"])
def test_a_wrong_origin_is_refused_on_the_websocket_handshake(app: FastAPI, origin: str) -> None:
    client = TestClient(app)
    headers = {"Origin": origin}
    with pytest.raises(WebSocketDenialResponse) as refused, client.websocket_connect(APP_SOCKET, headers=headers):
        pass
    answer = refused.value
    assert_forbidden_origin(answer.status_code, answer.headers.get("content-type"), answer.json())


def test_a_write_from_the_app_passes_the_checks(app: FastAPI) -> None:
    # The route has no POST, so 405 shows the request went past both checks to the router.
    response = TestClient(app, base_url=APP_URL).post(LIVE, headers={"Origin": "http://127.0.0.1:4200"}, json={})
    assert response.status_code == 405


def test_a_read_needs_no_origin_check(app: FastAPI) -> None:
    # Without CORS headers the page that sent it cannot read the answer.
    response = TestClient(app, base_url=APP_URL).get(LIVE, headers={"Origin": FOREIGN_ORIGIN})
    assert response.status_code == 200
    assert_documented_headers(response.headers)


@pytest.mark.parametrize("origin", ["http://localhost:4200", "http://127.0.0.1:4200", None])
def test_the_app_opens_the_websocket_and_gets_the_connected_frame(app: FastAPI, origin: str | None) -> None:
    headers = {} if origin is None else {"Origin": origin}
    with TestClient(app).websocket_connect(APP_SOCKET, headers=headers) as socket:
        frame = socket.receive_json()
        socket.send_json({"type": "ping"})
    assert frame == {"v": 1, "type": "connected", "boot_id": app.state.boot_id}


def test_the_allowed_hosts_follow_the_configured_port() -> None:
    settings = Settings(control_token=SecretStr("ab" * 32), http_port=14200)
    app = create_app(settings, engine=None, control_probe=lambda: False)
    assert TestClient(app, base_url="http://localhost:14200").get(LIVE).status_code == 200
    assert TestClient(app, base_url=APP_URL).get(LIVE).status_code == 403
    write = TestClient(app, base_url="http://localhost:14200").post(LIVE, headers={"Origin": APP_URL})
    assert write.status_code == 403
    csp = TestClient(app, base_url="http://localhost:14200").get(LIVE).headers["content-security-policy"]
    assert "connect-src 'self' ws://localhost:14200 ws://127.0.0.1:14200;" in csp


def test_api_errors_carry_the_headers(app: FastAPI) -> None:
    response = TestClient(app, base_url=APP_URL).get("/api/v1/no-such-route")
    assert response.status_code == 404
    assert_documented_headers(response.headers)


def test_an_unexpected_failure_is_a_generic_500_with_the_headers(app: FastAPI) -> None:
    def fail() -> None:
        raise RuntimeError("private text that must not reach the answer")

    app.add_api_route("/api/v1/fail", fail)
    response = TestClient(app, base_url=APP_URL, raise_server_exceptions=False).get("/api/v1/fail")
    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "INTERNAL"
    assert "private text" not in response.text
    assert_documented_headers(response.headers)


LAN_KEY = "cd" * 32
LAN_URL = "http://192.168.1.10:4200"


@pytest.fixture
def lan_app() -> FastAPI:
    settings = Settings(control_token=SecretStr("ab" * 32), lan_address="192.168.1.10", lan_key=SecretStr(LAN_KEY))
    return create_app(settings, engine=None, control_probe=lambda: False)


def test_an_unpaired_lan_device_is_refused_and_a_wrong_key_does_not_pair(lan_app: FastAPI) -> None:
    client = TestClient(lan_app, base_url=LAN_URL, follow_redirects=False)
    refused = client.get(LIVE)
    assert_forbidden_origin(refused.status_code, refused.headers.get("content-type"), refused.json())
    wrong = client.get("/api/v1/lan/pair/" + "ef" * 32)
    assert wrong.status_code == 403
    assert "set-cookie" not in wrong.headers
    # The pairing link works only on the LAN host, never from another name.
    assert TestClient(lan_app, base_url=APP_URL).get("/api/v1/lan/pair/" + LAN_KEY).status_code == 403


def test_a_key_or_a_cookie_that_is_not_ascii_is_refused_like_any_wrong_one(lan_app: FastAPI) -> None:
    client = TestClient(lan_app, base_url=LAN_URL, follow_redirects=False)
    assert client.get("/api/v1/lan/pair/" + "é" * 64).status_code == 403
    # Bytes, because the client refuses to send such a header as text.
    assert client.get(LIVE, headers={b"Cookie": "lyrveil_lan=é".encode()}).status_code == 403


def test_the_pairing_link_pairs_the_device_for_rest_and_the_websocket(lan_app: FastAPI) -> None:
    client = TestClient(lan_app, base_url=LAN_URL, follow_redirects=False)
    paired = client.get("/api/v1/lan/pair/" + LAN_KEY)
    assert paired.status_code == 303
    assert paired.headers["location"] == "/"
    cookie = paired.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    # The cookie is derived from the key, never the key itself.
    assert LAN_KEY not in cookie
    assert client.get(LIVE).status_code == 200
    write = client.post(LIVE, headers={"Origin": LAN_URL}, json={})
    assert write.status_code == 405
    with client.websocket_connect("ws://192.168.1.10:4200/ws", headers={"Origin": LAN_URL}) as socket:
        assert socket.receive_json()["type"] == "connected"


def test_lan_access_leaves_the_local_app_unchanged(lan_app: FastAPI) -> None:
    local = TestClient(lan_app, base_url=APP_URL)
    assert local.get(LIVE).status_code == 200
    # A page of the LAN address cannot write to the local one, which asks for no pairing.
    assert local.post(LIVE, headers={"Origin": LAN_URL}, json={}).status_code == 403
    # Another LAN address is still refused, paired cookie or not.
    other = TestClient(lan_app, base_url="http://192.168.1.11:4200")
    assert other.get(LIVE).status_code == 403


def test_a_lan_host_name_pairs_and_its_address_is_refused() -> None:
    # ADR 0053: with a host name, the app answers on that name only, so the URL survives a new DHCP address.
    settings = Settings(control_token=SecretStr("ab" * 32), lan_address="home-pc.local", lan_key=SecretStr(LAN_KEY))
    app = create_app(settings, engine=None, control_probe=lambda: False)
    client = TestClient(app, base_url="http://home-pc.local:4200", follow_redirects=False)
    assert client.get(LIVE).status_code == 403
    assert client.get("/api/v1/lan/pair/" + LAN_KEY).status_code == 303
    assert client.get(LIVE).status_code == 200
    origin = {"Origin": "http://home-pc.local:4200"}
    with client.websocket_connect("ws://home-pc.local:4200/ws", headers=origin) as socket:
        assert socket.receive_json()["type"] == "connected"
    assert TestClient(app, base_url="http://192.168.1.10:4200").get(LIVE).status_code == 403


HTTPS_URL = "https://192.168.1.10:4243"
CERTIFICATE = "/api/v1/lan/certificate"


@pytest.fixture
def https_app(tmp_path: Path) -> FastAPI:
    settings = Settings(
        control_token=SecretStr("ab" * 32), lan_address="192.168.1.10", lan_key=SecretStr(LAN_KEY), https_port=4243
    )
    return create_app(settings, engine=None, control_probe=lambda: False, lan_certificate_folder=tmp_path)


def test_a_device_pairs_on_the_https_address_with_a_cookie_of_that_address(https_app: FastAPI) -> None:
    client = TestClient(https_app, base_url=HTTPS_URL, follow_redirects=False)
    assert client.get(LIVE).status_code == 403
    paired = client.get("/api/v1/lan/pair/" + LAN_KEY)
    assert paired.status_code == 303
    # Relative, so the phone stays on HTTPS.
    assert paired.headers["location"] == "/"
    cookie = paired.headers["set-cookie"]
    # What a browser asks of a `__Host-` cookie: Secure, the path / and no Domain.
    assert cookie.startswith("__Host-lyrveil_lan=")
    assert "; Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/" in cookie
    assert "Domain" not in cookie
    assert LAN_KEY not in cookie
    assert client.get(LIVE).status_code == 200
    assert client.post(LIVE, headers={"Origin": HTTPS_URL}, json={}).status_code == 405
    with client.websocket_connect("wss://192.168.1.10:4243/ws", headers={"Origin": HTTPS_URL}) as socket:
        assert socket.receive_json()["type"] == "connected"


def test_the_http_address_still_pairs_while_https_is_on(https_app: FastAPI) -> None:
    client = TestClient(https_app, base_url=LAN_URL, follow_redirects=False)
    cookie = client.get("/api/v1/lan/pair/" + LAN_KEY).headers["set-cookie"]
    assert cookie.startswith("lyrveil_lan=")
    assert "Secure" not in cookie
    assert client.get(LIVE).status_code == 200


def test_the_cookie_of_plain_http_does_not_open_the_https_address(https_app: FastAPI) -> None:
    http = TestClient(https_app, base_url=LAN_URL, follow_redirects=False)
    value = http.get("/api/v1/lan/pair/" + LAN_KEY).cookies["lyrveil_lan"]
    https = TestClient(https_app, base_url=HTTPS_URL)
    # A browser sends the cookies of an address to every port of it, so both names can arrive.
    assert https.get(LIVE, headers={"Cookie": f"lyrveil_lan={value}"}).status_code == 403
    both = f"lyrveil_lan={value}; __Host-lyrveil_lan={value}"
    assert https.get(LIVE, headers={"Cookie": both}).status_code == 200


@pytest.mark.parametrize(
    ("url", "origin"),
    [
        (HTTPS_URL, LAN_URL),
        (HTTPS_URL, "http://192.168.1.10:4243"),
        (HTTPS_URL, APP_URL),
        (LAN_URL, HTTPS_URL),
        (APP_URL, HTTPS_URL),
    ],
)
def test_each_address_takes_writes_from_its_own_pages_only(https_app: FastAPI, url: str, origin: str) -> None:
    client = TestClient(https_app, base_url=url, follow_redirects=False)
    client.get("/api/v1/lan/pair/" + LAN_KEY)
    assert client.get(LIVE).status_code == 200
    assert client.post(LIVE, headers={"Origin": origin}, json={}).status_code == 403


def test_an_unpaired_device_gets_the_certificate_and_nothing_else(https_app: FastAPI) -> None:
    for url in (LAN_URL, HTTPS_URL):
        client = TestClient(https_app, base_url=url, follow_redirects=False)
        # 404, not 403: the request reached the route, which has no certificate to give yet.
        assert client.get(CERTIFICATE).status_code == 404
        assert client.post(CERTIFICATE, json={}).status_code == 403
        for path in ("/api/v1/lan", CERTIFICATE + "/", LIVE):
            assert client.get(path).status_code == 403, path
    # A foreign name gets nothing, the certificate included.
    assert TestClient(https_app, base_url="https://evil.example:4243").get(CERTIFICATE).status_code == 403


def test_without_https_an_unpaired_device_gets_no_certificate(lan_app: FastAPI) -> None:
    assert TestClient(lan_app, base_url=LAN_URL).get(CERTIFICATE).status_code == 403
