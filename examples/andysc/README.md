# CheerLightsQ: AndySC handoff, version 2

Dynamic Devices · 4 December 2026 · Assisted-by: Briar

This pack starts an **independent strict-PQC lab** using Docker. It includes
Nginx HTTPS, Mosquitto MQTTS/native WSS and an HTTP-to-MQTTS colour adapter.
It does not deploy to Andy's site or change the running Dynamic Devices lab.

## Andy: keep the HTML and AJAX request

The original page posts `{"colour":"purple"}` and expects `{"success":1}`.
Keep the UI and existing `fetch()` unchanged. Replace just:

```javascript
const webhookUrl = '/cgi-bin/cheerlights_webhook.pl';
```

with the address of **your own Docker host**, for example:

```javascript
const webhookUrl = 'https://YOUR-LAB-HOST:8090/api/cheerlights';
```

Replace the placeholder with your real DNS name for an independent installation.
For Andy's hosted experiment, the API is now deployed at
`https://mqtt.dynamicdevices.co.uk:8090/api/cheerlights` (4 December 2026).
His page is https://stanford-clark.com/cheerlightsQ/ . See the
[hosted webhook guide](https://github.com/DynamicDevices/pqc-testing/blob/main/docs/andysc-webhook.md)
for the tested path, certificate requirements and limits. The Docker inventories
below describe our local validation image, not this hosted installation.
`andysc-webhook.patch` shows the one-line change for Andy's original page.
Replace its hostname placeholder before applying it. His full original HTML is
not redistributed. `docker/www/cheerlights/index.html` is a new MIT-licensed
example using the same JSON contract and `/api/cheerlights` for same-origin
hosting. No MQTT credentials or MQTT client are placed in that page.

The adapter holds a separate random private broker password on the server.
It accepts only the eleven lowercase colours and publishes only to `cheerlights`.
HTTP200/success1 means the broker acknowledged publication, not that every LED
changed. This unchanged tile UI sends colours; it is not an MQTT subscriber and
does not mirror changes from other clients. The direct-WebSocket experiment is
separate at `/direct/` and deliberately uses the public `pqc-demo` identity.

## Run locally

Prerequisites: Docker Engine/Desktop with Compose v2, an internet connection to
pull the official Debian base/packages, and free TCP ports8090/8890/8891.
The shell wrapper needs a POSIX shell and `tar`; no host Python or MQTT SDK.
Use the scripts under `docker/`, not Docker from inside an unprivileged Proxmox
guest that lacks compatible support. Do not enable privileged/nested mode to
make this pack run; use an appropriate Docker host.

```sh
cd docker
sh docker.sh build
sh docker.sh init localhost https://stanford-clark.com
sh docker.sh up
sh docker.sh test
sh docker.sh boms
sh docker.sh versions
```

`up` waits for a real CA/hostname-verified strict-TLS health check, which also
rejects unexpected wildcard listening ports. `test` runs25 protocol controls and
10 adapter checks, including independent MQTTS receipt, JSON errors, CORS and429.
It uses the private test identity internally; the password is never printed.
Negative clients use the normal client OpenSSL policy so they can genuinely
offer forbidden algorithms; the server's strict policy stays unchanged.
Tests consume the API rate-limit allowance: wait a minute after tests before
interactive colour clicks or another test run. A failed test is not a pass.

Open `https://localhost:8090/`. The routes are `/cheerlights/` (Andy-style HTTP
adapter), `/direct/` (browser MQTT) and `/api/cheerlights` (POST/OPTIONS JSON API).
The direct example assumes external WSS port8891; if remapping that port, update
its WebSocket URL too. Its public identity is enabled explicitly in the broker
ACL and is separate from the adapter's private write-only identity.

## Ports: EXPOSE versus publishing

| Purpose | Container port | Default host publication |
| --- | --- | --- |
| HTTPS pages and colour API | 8090/TCP | `127.0.0.1:8090:8090` |
| Native MQTTS | 8890/TCP | `127.0.0.1:8890:8890` |
| Direct MQTT over secure WebSocket | 8891/TCP | `127.0.0.1:8891:8891` |

`EXPOSE` in the Dockerfile is metadata. Compose `ports:` actually publishes
ports. No plaintext1883, HTTP80, UDP, host network, privileged mode, Docker socket
or raw adapter port is exposed. The HTTP adapter has an internal Unix socket.

For other local host ports, copy `docker/.env.example` to `docker/.env` and set
`HTTPS_PORT`, `MQTTS_PORT`, `WSS_PORT`. Container-side ports remain unchanged.
The container's own test suite uses its internal ports; also check the published
route from the actual client/network before claiming remote acceptance.

## Let Andy or others reach your host

1. Choose a DNS name you control, pointing at your Docker host. Start with a new
   Compose project if you already initialised a different hostname. For example:

   ```sh
   export COMPOSE_PROJECT_NAME=cheerlightsq-public
   sh docker.sh init lab.example.org https://stanford-clark.com
   ```

2. Set `BIND_ADDRESS=0.0.0.0` explicitly in `.env`, or export it before `up`.
   This is a deliberate exposure decision, not the default. Review host/router
   firewall and NAT rules for the specific ports you need. Docker port publishing
   can bypass some host-firewall front ends: verify effective ingress from a
   separate machine, not just a successful `docker compose` command. Bind to a
   specific LAN address instead when appropriate. For IPv6, review and test an
   explicit mapping; this pack's default example is IPv4.
3. Keep port8090 for the API. Publish8890 if devices need MQTTS and8891 only if
   using the direct-browser experiment; remove unused `ports:` entries. Services
   still communicate internally. Removing a mapping does not disable a listener
   inside Docker's private network. Do not add a classical-TLS proxy in front and
   then claim browser-to-lab PQC.
4. The second `init` argument is an exact comma-separated HTTPS-origin allowlist,
   e.g. `https://stanford-clark.com,https://www.stanford-clark.com`. No paths,
   trailing slash or wildcard. The lab's own `https://HOST:8090` is added.
   If remapping HTTPS, include its actual browser origin in that list. Preflight
   and JSON POST are supported. CORS is not authentication; command-line clients
   can omit or forge Origin. The colour API is intentionally public and limited
   to12 accepted changes/minute/client and60/minute globally. Add genuine user
   authentication before using this pattern for private controls.

The code is a lab starting point, not a production hosting service or security
certification. Its container shares a Linux kernel with its host; the three
processes share one unprivileged UID. Keep Docker and Debian security updates
current. The private lab CA is not a public-WebPKI certificate.

## Certificates and trust

`init` creates fresh **ML-DSA-65** CA/leaf keys. The leaf is valid30days and has
the supplied DNS SAN plus localhost for internal acceptance. The CA is valid
365days. A single leaf covers all ports. Do not reuse the Dynamic Devices lab CA
or copy a key from someone else's pack. The key exchange is **hybrid
X25519MLKEM768**, not a pure-ML-KEM-only connection; authentication uses ML-DSA-65.
TLS1.3 and that group/signature policy are enforced on all three endpoints.

```sh
sh docker.sh ca > lab-ca.pem
sh docker.sh fingerprint
```

The first command exports only the public CA. Independently confirm its SHA256
certificate fingerprint before trusting it in a browser/client. For a human
lab-only warning exception, independently check the displayed **leaf**
fingerprint instead; it is not the CA fingerprint. Exceptions are browser/profile
specific and are not ordinary CA validation. Installing the verified CA is the
more repeatable route. These scripts never alter browser/OS trust or bypass TLS.
Browser compatibility for ML-DSA remains a separate requirement. Certbot's usual
RSA/ECDSA public-CA certificates do not preserve this strict authentication profile.

The CA signing key is in the separate `pqc-authority` named volume, mounted only
by bootstrap. The running service sees public CA, leaf key, broker password hashes
and private adapter/test passwords in its read-only `pqc-state` volume; modes0600.
Docker administrators can access volumes: that is not protection from the host.
Do not export either private volume, put it in a ZIP or add it to Git.

No automatic certificate renewal is included. Before expiry, create a fresh
Compose project, initialise a new lab and deliberately distribute/verify the new
CA. `init` refuses any nonempty state rather than silently replacing identity.
`down` stops this Compose project and preserves its private volumes. Do not add
`-v` or run `docker system prune`: that can destroy keys or unrelated resources.

## SBOM, CBOM and evidence

`boms/` contains the actual reviewed validation build's:

- `sbom.spdx.json`: SPDX2.3 installed-package inventory and `/app` file hashes.
- `cbom.cdx.json`: CycloneDX1.6 crypto assets, libraries, public certificate
  metadata and evidence labels (observed / configured / inferred).
- `acceptance.json`: machine-readable results for the same exact local image.
- `build-provenance.json`: image ID, versions, package count, linkage and source hashes.

The image ID is a **local Docker image-config digest**, not a registry manifest
digest; no prebuilt image is published. Builds use the moving maintained
`debian:13-slim` tag and current Debian packages. Re-running the build is
repeatable but not claimed bit-for-bit reproducible. Regenerate inventories
after every rebuild; `boms` refuses mismatched or failed image evidence.

Inventories do not assert FIPS certification, complete crypto discovery, licence
clearance or absence of vulnerabilities. Package licences remain NOASSERTION
where not audited. The browser, Tailwind CDN, Docker host and existing Proxmox
lab are outside this image inventory. SHA-1 in the CBOM is the RFC6455 Upgrade
proof, not certificate authentication. Private values are excluded.

To regenerate: start your image, run `sh docker.sh test`, then
`sh docker.sh boms ../my-boms`. From the pack root, validate with an existing
Python `jsonschema` installation and the supplied pinned-schema helper:

```sh
python3 review/validate_boms.py --fetch-schemas
```

On Debian the validator dependency is `python3-jsonschema`. The helper downloads
only the two official tagged public schemas, checks their recorded SHA256, then
validates locally; no SBOM/CBOM is uploaded. Offline users can supply a directory
of those exact schemas with `--schema-dir`. Read `TEST-RESULTS.md` for evidence
and limits. Public source/release locations are recorded in `RELEASE.md`.

## Attribution and scope

Andy's colour-tile page at https://stanford-clark.com/cheerlights/ was inspected
on 4 December 2026 to match its webhook contract. No broader licence for his
original page or Tailwind is asserted; his original HTML is not redistributed.
The included example UIs and Dynamic Devices' client/adapter/tooling
contributions are MIT (see `docker/LICENSE`). Building this pack does not change
Andy's site, host firewall/DNS, browser trust or an existing server. Website/CDN TLS is
separate: PQC on the MQTT hop alone never proves the browser/API hop is PQC.
