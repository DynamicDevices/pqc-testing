# Full live suite from the static site

The home page runs the same complete strict `server_test.Suite` (25 checks)
as the default `protocol_tests.py` command. It calls a
fixed lab API; it does not try to implement TLS controls in JavaScript.
The separate HTTPS and WebSocket buttons still test the visitor's browser.

Results list expected behaviour, observed evidence, elapsed time and verified
public certificate/protocol information. A PASS on a negative test means the
specific rejection was observed—not merely that a connection failed. ERROR,
timeout, CORS or unsupported browser failures are never successful negatives.
Strict listeners use hybrid X25519MLKEM768 with ML-DSA-65 authentication.
Legacy public-CA ECDSA listeners do not meet the requirement and are never a
fallback. This is a feasibility demonstration, not compliance.

The API probes connect through server loopback, retaining the public SNI/name
and real certificate verification. They do not prove the Internet network path,
the visitor's negotiated TLS parameters, physical firmware operation or CI image
builds. GitHub Pages' own hosting TLS is also a separate connection.

## Reproduce the API

First set up the strict lab listeners using the repository
instructions. Both Python ssl and `/usr/bin/openssl` need OpenSSL 3.5 or newer.
Use the lab hostname from `lab_api.py`, or adapt that source deliberately for
your own fixed deployment; visitors cannot provide a target at runtime.

Install `lab_api.py`, `server_test.py`, `protocol_tests.py`, `transport_test.py`
and `websocket_tls.py` as root-owned source in `/opt/pqc-test-api`. Create a
dedicated `pqc-test-api` system account without a login. Install a root-owned
`/etc/pqc-test-api` directory, group-readable only by that service identity.
Place the existing restricted lab MQTT password in its `mqtt-password` file
(mode0640, root:pqc-test-api). Never use a production credential or put it in
the repository. Copy only the PUBLIC lab CA into `ca.pem`.

Create `/etc/pqc-test-api/config.json`, mode0640 root:pqc-test-api:

```json
{
  "password_file": "/etc/pqc-test-api/mqtt-password",
  "ca_file": "/etc/pqc-test-api/ca.pem",
  "public_ca_file": "/etc/ssl/certs/ca-certificates.crt"
}
```

Review and install `deploy/lab-api.service` and `deploy/lab-api.socket` into
`/etc/systemd/system`. Review the service's OpenSSL configuration path for
your installation: it must permit BOTH configured signature profiles rather
than imposing ML-DSA-only authentication on public-CA client probes. The socket
is root-managed, readable/writable only by the API user and Nginx group; no TCP
backend listener exists. Activate the socket with systemd. The service refuses
to start as an ordinary public HTTP listener.

Integrate `deploy/lab-api.nginx.conf` into the existing strict HTTPS8090 server.
Add the documented rate/connection zones and exact-origin map inside `http{}`. Preserve TLS,
certificates, confinement and existing static routes. Configure the exact
GitHub Pages origin and strict same-origin lab origin in `lab_api.ORIGINS` for your
deployment. Validate Nginx before reloading. Preserve private before-images
and stop the new socket/service and restore only changed API/Nginx files to
roll back; never weaken existing controls to make it work.

## Security and operations

Only `POST /api/tests` with `{}` and exact allowed Origin is accepted. Preflight
permits only POST and Content-Type. There are no targets, commands, topics,
credential fields or selectable executables in requests. CORS is not user
authentication: non-browser callers can forge Origin. The service is public.
Nginx limits request rate, connections and body size; the backend enforces one
active suite globally and a60-second cooldown. Workers have a180-second hard
deadline, process-group cleanup, bounded result schema and no raw process logs.
No polling, automatic background runs or public firmware-build trigger exists.
Do not treat these controls as a guarantee against denial of service.

The service has no capabilities, a read-only filesystem, restricted syscall and
address families, CPU/memory/task limits and no-new-privileges. Private MQTT
credentials stay in service-readable files, never the browser. Review additional
host-specific hardening without silently removing installed controls.

Check offline with `python3 -m unittest discover -s tests -v` and the existing
Node tests. Verify the actual25 strict rows from the deployed API, correct CORS,
invalid-input denial, cooldown/busy handling and unchanged existing TLS tests.
Then verify the Pages UI and real browser delivery separately. An API deployment
alone does not release the Pages frontend.

The Cheerlights subpage uses direct strict WSS8891 with transient operator
credentials and unique lab topics, not a server-side colour bridge. It does
not publish to the global CheerLights network or control a real light.
