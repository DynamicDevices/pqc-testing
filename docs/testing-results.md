# Latest recorded server test results

## PQC SSH / Mac client — 4 December 2026

The [SSH lab page](https://dynamicdevices.github.io/pqc-testing/ssh/) and
[source-pack guide](../examples/oqs-ssh/README.md) record twelve live controls
using an earlier native Intel Mac OQS client: valid ML-KEM/X25519 exchange and
ML-DSA server/user login; wrong ML-DSA user rejection; classical exchange,
host-signature and user-key rejection; wrong pin, root, remote-forwarding and
password-only rejection; genuine interactive shell with correct PTY ownership
and no effective/ambient user capabilities; authentication after 25 seconds
connected; and rejection after disposable-key revocation. Test private keys
were removed. This is historical evidence, not a new server run.

The current v8 public pack builds `ssh`, `ssh-keygen` and `scp`, then stops.
It passed shell syntax, standalone mocked-toolchain installation, existing-prefix
protection and public-archive checks. Those are not native compilation or live
file-transfer proof. Native `scp`, server SFTP/actual transfers and the revised
Homebrew orchestration remain unverified. The earlier full suite was Intel,
not an independent Apple Silicon suite. No live server settings changed for
this publication. Docker SBOM/CBOM evidence does not cover this SSH artifact.

## Public browser profile — 4 December 2026

At09:11:10GMT, the then-named `python3 browser_test.py --json` against the public lab returned
**17 PASS · 0 FAIL · 0 ERROR**, using Python/OpenSSL3.5.5 and only the deliberately
public demo identity. HTTPS8091 and native WSS8892 require TLS1.3/X25519MLKEM768
but use **classical public-CA ECDSA authentication**, not ML-DSA.

| Checks | Results |
| --- | --- |
| HTTPS and WSS hybrid TLS, public CA/hostname validation | 2PASS |
| Both reject X25519-only exchange, TLS1.2, wrong name and untrusted CA | 8PASS |
| HTTPS200 lab page; WSS MQTT5/QoS1 exact delivery on unique demo topic | 2PASS |
| Reject bad and empty MQTT credentials | 2PASS |
| Reject publication to private-browser, other-lab and system topics | 3PASS |

The actual browser also passed HTTPS/Ajax JSON and direct WSS MQTT3.1.1/QoS0
exact round-trip tests with the prefilled public login, without trust bypasses.
Browser JS cannot expose the negotiated TLS algorithms. That observation was on
the lab-hosted page; it is not yet a claim about a GitHub Pages deployment.
The public account's ACL is restricted to `lab/browser/pqc-demo/#`; existing
private account hashes and server TLS/security configuration were preserved.
Anyone can read/inject within the demo subtree: no private data belongs there.
See [browser-profile reproduction and limitations](browser-tests.md).

## Strict ML-DSA profile — 3 December 2026

Public lab: `mqtt.dynamicdevices.co.uk`, **3 December 2026 at18:07:31GMT**.
**25 PASS · 0 FAIL · 0 ERROR**. This is a dated run, not ongoing monitoring.
Client Python TLS and OpenSSL CLI both used OpenSSL3.5.5.

[Full terminal report with observations and meanings](results/2026-12-03-server-tests.txt)
is rendered from that run's saved results, using the current report formatter.
It is not a new network run. [Reproduction command](server-tests.md).

## HTTPS — port8090

| Check | Result | Time |
| --- | --- | --- |
| PQC TLS | PASS |249ms |
| Reject classical group | PASS |111ms |
| Reject classical signature | PASS |107ms |
| Reject TLS1.2 | PASS |104ms |
| Reject wrong name | PASS |106ms |
| Reject untrusted CA | PASS |114ms |
| HTTPS page | PASS |235ms |

## MQTTS / MQTT — port8890

| Check | Result | Time |
| --- | --- | --- |
| PQC TLS | PASS |216ms |
| Reject classical group | PASS |112ms |
| Reject classical signature | PASS |129ms |
| Reject TLS1.2 | PASS |116ms |
| Reject wrong name | PASS |114ms |
| Reject untrusted CA | PASS |99ms |
| MQTT publish/subscribe | PASS |568ms |
| MQTT reject bad password | PASS |237ms |
| MQTT reject forbidden topic | PASS |350ms |

## WebSocket tests — MQTT over WSS, port8891

| Check | Result | Time |
| --- | --- | --- |
| WSS PQC TLS | PASS |318ms |
| WSS reject classical group | PASS |105ms |
| WSS reject classical signature | PASS |208ms |
| WSS reject TLS1.2 | PASS |111ms |
| WSS reject wrong name | PASS |210ms |
| WSS reject untrusted CA | PASS |195ms |
| WSS MQTT publish/subscribe | PASS |794ms |
| WSS MQTT reject bad password | PASS |437ms |
| WSS MQTT reject forbidden topic | PASS |477ms |

WSS negotiates HTTP101 with the `mqtt` subprotocol, then performs authenticated
MQTT5 QoS1 exact topic/payload delivery. TLS terminates at Mosquitto itself.
There is no HTTP-to-MQTT adapter or reverse-proxy TLS substitution.

## Protocol and certificate evidence

All three endpoints observed TLS1.3, hybrid **X25519MLKEM768**, handshake
signature **mldsa65**, and cipher **TLS_AES_256_GCM_SHA384**. Application
connections also checked the actual ServerHello group0x11ec, rather than
trusting an HTTP header or configured policy alone.

The verified shared leaf has subject/SAN `mqtt.dynamicdevices.co.uk`, issuer
`Dynamic Devices PQC Test CA`, ML-DSA-65 public key and ML-DSA-65 certificate
signature. CA and hostname verification passed. Leaf SHA256:
`91e46ac6a90bd5886b529a1ccd58fe189861673e554b6dae5f50b5210129afc7`.
Valid3December2026 14:39:22UTC through2January2027 14:39:22UTC.
The full report records29full days remaining at the time of this run.

For negative checks, PASS means the expected TLS/certificate/MQTT rejection
was observed. Timeouts and connection failures are errors, never PQC proof.
The classical controls specifically offer X25519-only key exchange or RSA-only
authentication; this is not exhaustive testing of every classical algorithm.

## Browser preflight — separate, blocked

On3December2026, Brave browser navigation to
`https://mqtt.dynamicdevices.co.uk:8891/mqtt` stopped with
`net::ERR_CERT_AUTHORITY_INVALID`. This is a TLS trust preflight on the native
WSS listener, not a successful HTTP Upgrade or browser MQTT delivery test.
No warning bypass or browser trust modification was performed.

The private lab CA is not trusted by this browser. Once trust is deliberately
configured by the operator, full ML-DSA certificate authentication and hybrid
key-exchange support still need proving. Do not infer either from this error,
or claim browser success from the Python results. Browser JavaScript cannot
independently inspect the negotiated TLS group/signature algorithms.

Assisted-by: Briar
# Strict-only page/API release — 4 December 2026

At11:35:38GMT, the complete strict API returned **25 PASS,0 FAIL,0 ERROR**
over verified HTTPS8090. The API response used schema2 and the exact GitHub
Pages CORS origin. Its earlier ECDSA8091 execution route was removed (POST
returned403). No server TLS policy or broker authentication/ACL was weakened.

This is server-originated loopback protocol evidence. It does not verify a
browser version, physical board, external network path, global CheerLights or
an in-browser emulator. The direct browser/colour tests use strict8090/8891
and no classical fallback; browser support remains explicitly unverified.

Local release checks:104 Python regression tests and25 JavaScript tests passed,
including a synthetic strict-WSS colour round trip that changes the preview
only after exact message delivery. CI and Pages deployment are separately
recorded by their exact repository workflow runs, not implied by these checks.

See [how to run each test](test-guide.md) and
[strict browser verification](browser-compatibility.md).
# Shared PQC CheerLights channel — 4 December 2026

At **12:43 GMT**, the strict broker passed eight public-account checks: a raw
sender and a WSS sender each delivered `purple` to two independent subscribers
(one raw, one WSS); both ports rejected bad passwords and forbidden topics;
both retained access to the documented demo subtree. The existing strict suite
also passed **25/25**, including classical-only rejection. Public CA/hostname
verification, TLS1.3, X25519MLKEM768 and ML-DSA-65 were unchanged.

These real clients ran on server loopback, not in a browser. No physical lights
or worldwide CheerLights service were tested or changed. Browser compatibility
remains unverified. The shared `cheerlights` topic uses recognised lowercase
colour names, not JSON, and no retained state. See [setup](cheerlights.md).
