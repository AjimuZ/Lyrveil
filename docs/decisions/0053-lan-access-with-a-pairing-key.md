# ADR 0053: Opt-in access from the home network with a pairing key

Status: accepted (2026-12-10), amended 2026-12-15 (host name) and 2026-12-16 (pairing inside the app). Supersedes, in part:
[ADR 0017](0017-local-only-security-model.md) (the rule that LAN exposure is unsupported). Owner requests of 2026-12-10
2026-12-15 and 2026-12-16.

## Context
- [ADR 0017](0017-local-only-security-model.md) publishes the app on `127.0.0.1:4200` only, has no login, and says
  that LAN access needs authentication and a new ADR.
- On 2026-12-10 the owner asked to open the app from their phone on the same Wi-Fi.
- The chats, memories and images are intimate. Anyone else on the network must not reach them.
- A plain HTTP page on a LAN address is not a secure context, so browsers hide `crypto.randomUUID` there. The
  conversation screen used it for the id of each sent message.

## Decision
- LAN access is off by default. `.env` turns it on with two values set together: `LYRVEIL_LAN_ADDRESS`, the
  computer's IPv4 address or host name on the home network, and `LYRVEIL_LAN_KEY`, 64 random hexadecimal characters.
  `LYRVEIL_BIND_ADDRESS=0.0.0.0` publishes the port on that interface.
- Amended 2026-12-15: the router hands out the IPv4 address by DHCP, so it can change and break the phone's bookmark
  and pairing. The owner asked for one fixed URL, such as `http://home-pc.local:4200`, with the name Windows announces over mDNS.
  `LYRVEIL_LAN_ADDRESS` therefore also accepts a DNS host name, stored lowercase; `localhost` names are refused like
  loopback addresses. Only the configured name passes the Host check, not the address it resolves to, so DNS
  rebinding stays blocked: a page on another name still sends its own Host.
- A device is paired once by opening `http://<LAN address>:<port>/api/v1/lan/pair/<LAN key>`. `LocalOnlyMiddleware`
  answers that link before any route: with the right key, on the LAN host, it sets the cookie `lyrveil_lan` and
  redirects to the app. The cookie is `HttpOnly`, `SameSite=Strict`, lasts a year, and holds an HMAC of the key, not
  the key.
- Every request and WebSocket handshake to the LAN host must carry that cookie, besides the Host and Origin checks of
  ADR 0017, which now also accept `<LAN address>:<port>` and its `http://` origin. A request without the cookie gets
  the same `403 FORBIDDEN_ORIGIN`. Static files are served without the cookie, because they hold no user data.
- The pairing link is never logged: nginx turns its access log off for `/api/v1/lan/`, and uvicorn has no access log.
- A new key unpairs every device. Requests to `localhost` and `127.0.0.1` do not change.
- The frontend builds message ids with `crypto.getRandomValues` when `crypto.randomUUID` is missing.
- Amended 2026-12-16: on an iPhone, Lyrveil added to the Home Screen as a web app keeps its own cookies, apart from
  Safari's, and has no address bar to open the pairing link in, so the owner's paired Safari did not pair the icon.
  The app now pairs from inside: when an API call is refused with `FORBIDDEN_ORIGIN` on a name other than
  `localhost`, `127.0.0.1` or `[::1]`, the shell shows only the pairing screen (`core/lan/`), with one field for the
  pairing link or the key alone. It sends `GET /api/v1/lan/pair/<key>` to its own origin with `fetch`, so the cookie
  lands in that app's store, then reloads at `/`. A wrong key is answered there with the reason. The backend is
  unchanged: it still answers an unpaired device and a foreign Host with the same 403, so the screen can also appear on
  a name that is not the LAN address, where pairing is refused.
- The Windows firewall rule that admits the port from the local subnet is the owner's to add. Lyrveil does not
  change firewall settings.

## Alternatives
- For the fixed URL: a DHCP reservation on the router keeps the IPv4 address, but it needs the router's settings,
  which Lyrveil cannot reach; a list of several LAN hosts is more than one owner with one computer needs.
- A login with a password: more screens and a stored hash. With one user and one home network, a long random key
  that pairs each device once protects the data as well.
- Allowing the LAN address without a key: anyone on the Wi-Fi, a guest's phone included, would read every chat.
- A reverse proxy with HTTPS and client certificates: the most secure, but it needs a certificate on the phone and a
  new container, which is too much for a home network.
- For the Home Screen app: opening the icon in Safari (iOS "Open as Web App" off) works without code, but loses the
  full screen; a backend answer that tells "not paired" from "foreign Host" would show the screen only where pairing
  can work, but tells a stranger on the network that a Lyrveil host is there.

## Consequences
- `docs/security.md` and `docs/configuration.md` describe the two values and the pairing link.
- Traffic on the home network is plain HTTP, so a device on the same network that can capture packets could read it.
  The owner accepts this for a home network; HTTPS remains a possible later step.
- Mobile layouts can now be checked on a real phone, not only with emulation.
- A pasted key travels once, in the path of the page's own pairing request, which nginx does not log; the frontend
  never stores it.
