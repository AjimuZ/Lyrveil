# ADR 0093: HTTPS on the home network with a certificate made on this computer

Status: accepted (2026-12-24). Amends: [ADR 0053](0053-lan-access-with-a-pairing-key.md), which left HTTPS as a possible
later step. Follows [ADR 0092](0092-voice-messages-with-two-local-speech-models.md). Owner request of 2026-12-24: record
voice messages from the phone. What is built so far is in the [roadmap](../roadmap.md), P24.1.

## Context
- A browser gives the microphone only to a [secure page](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia).
  On this computer `http://localhost` counts as one. On the phone, `http://home-pc.local:4200` does not.
- No public authority signs a name like `home-pc.local` or a private address, because
  [nobody owns it alone](https://letsencrypt.org/docs/certificates-for-localhost/). The certificate must be made here, and
  the phone must be told to trust it.
- A phone that trusts an authority believes every site that authority signs. Whoever got its key could pass for any site.
- An iPhone asks for [RSA of 2048 bits or more, SHA-2, the name in the SAN, `serverAuth` and at most 825
  days](https://support.apple.com/en-us/103769).
- On an iPhone, Safari and the Home Screen app keep separate cookies (ADR 0053), and the certificate is installed from
  Safari, which may not be paired.

## Decision
- HTTPS is off by default. `LYRVEIL_HTTPS_PORT` turns it on, only together with the LAN access of ADR 0053. HTTP stays on
  its port, for this computer and for the phones already paired.
- A small nginx service of its own, `lyrveil-https`, ends TLS and passes everything to the frontend unchanged. It starts only
  when asked. When it is missing or broken, the app on the HTTP port works as before.
- One command makes the certificate on this computer, in a container without network: a root, and a server certificate
  signed by it for the LAN address only, both valid for 820 days. The key of the root is deleted in the same run, so
  nothing else can ever be signed with it. As a second barrier the root itself allows only that address (name constraints).
- The files are in `lan-tls/` of the data volume. A new certificate is made aside and takes the place of the old one only
  when it is complete and verified. The backups do not hold the folder.
- The backend tells the two addresses apart by the port in `Host`. Each one takes writes only from its own pages, and over
  HTTPS the pairing cookie is `__Host-lyrveil_lan`, with `Secure`. A device is therefore paired once on each address.
- `GET /api/v1/lan/certificate` gives the root also to a device that is not paired: it holds no secret, and without it the
  phone cannot open the page where it pairs. Everything else still asks for the pairing.
- No HSTS. It would hold for [every port of the name](https://www.rfc-editor.org/rfc/rfc6797#section-8.3), and the phone would no
  longer open the HTTP address.

## Alternatives
- One self-signed certificate that is both authority and server: its key must stay on the computer, and with it any site could be
  signed for that phone.
- Keeping the key of the root, so that a renewal needs nothing on the phone: the same danger, to save one installation
  every two years.
- TLS inside `lyrveil-frontend`: nginx does not start when a certificate is missing or damaged, and the app would stop
  on this computer too.
- A real domain with a public certificate: it needs a domain, an account and the internet at every renewal.
- A tunnel or a VPN service: a cloud account, against [ADR 0017](0017-local-only-security-model.md).

## Consequences
- The owner installs a certificate on each phone, by hand, and again after a new LAN address or after about two years.
- Only the published port of the service is added. It joins the network of the frontend and nothing else.
- The server's key is in the data volume, where the backend can read it too. It is worth only the LAN address.
- The HTTP address stays readable by whoever can capture the traffic of the home network.
- Apple's published code applies the name constraints of a root that the user trusts
  ([source](https://github.com/apple-oss-distributions/Security/blob/main/trust/trustd/SecPolicyServer.c)). Whether each
  Android version does is not known: there, the deleted key is the protection.
- Not tried on a real iPhone or Android phone.
