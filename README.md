# PQC testing

Post-quantum cryptography feasibility tests for Zephyr, firmware signatures,
MQTT over TLS (MQTTS), MQTT over secure WebSockets (WSS), and HTTPS, by Dynamic Devices.

This is an experimental test project, not a production-ready security stack
or a claim of PQC compliance. The harnesses test signatures, host loopback TLS
and emulated verification, plus live strict-PQC HTTPS/MQTTS connections. They do
not implement Zephyr TLS.
See [reproduction instructions](docs/reproduce.md) for setup, test order and
limitations.

## Mac tools for PQC SSH

The [PQC SSH page](https://dynamicdevices.github.io/pqc-testing/ssh/) has the
v8 public source pack, one-command Mac build and recorded test results.
It builds separate `ssh`, `ssh-keygen` and `scp`, then stops: no login-key
creation or connection. [Setup and use](examples/oqs-ssh/README.md) keep key
enrollment, server trust and connection/file-copy commands separate.
ML-KEM/X25519 exchange and ML-DSA-65 server/user authentication are required.
Earlier Intel SSH login/negative/interactive controls passed; native `scp`,
server SFTP/file transfer and revised Homebrew orchestration remain unverified.
The ZIP contains no keys and grants no SSH access. This is not an SSH SBOM/CBOM
or production assurance; Docker inventories cover a different artifact.

## Stand up your own Docker lab

The [AndySC v2 pack](examples/andysc/README.md) includes a non-root Docker lab
for strict-PQC HTTPS/API8090, MQTTS8890 and WSS8891. Ports default to localhost;
the guide explains deliberate external publication and certificate trust.
It also supplies an HTTP-to-MQTTS adapter matching Andy's existing AJAX contract
and a one-line webhook URL patch. The direct-WebSocket experiment stays separate.

Review the [SPDX SBOM](examples/andysc/boms/sbom.spdx.json),
[CycloneDX CBOM](examples/andysc/boms/cbom.cdx.json),
[test evidence](examples/andysc/boms/acceptance.json) and
[build provenance](examples/andysc/boms/build-provenance.json).
They describe the recorded local Docker image, not the live Proxmox lab or every
browser/device. [The versioned release](https://github.com/DynamicDevices/pqc-testing/releases/tag/andysc-pack-v2-20261204)
contains the PDF, ZIP and review artifacts; there is no prebuilt registry image.
See [how to read and regenerate the SBOM/CBOM](docs/inventories.md) for simple
commands, the meaning of each file and the limits of these inventories.

## Which browsers support the required PQC profile?

See the [browser compatibility list and verification steps](docs/browser-compatibility.md).
**No exact browser/version is verified here yet** for both X25519MLKEM768
exchange and ML-DSA-65 authentication on the strict HTTPS/WSS listeners.
Firefox/NSS and Chromium have relevant implementation work, but that is not
a completed browser test. The list records Firefox, Chrome/Chromium, Edge,
Safari and Chromium derivatives separately, with evidence and date requirements.

Success on the ECDSA-authenticated8091/8892 comparison listeners does **not**
qualify. There must be no classical fallback or certificate-warning bypass.
A server-side protocol-suite pass is not browser compatibility. The primary
page connects only to strict endpoints; unsupported clients must fail.

Start with the [simple guide to every test](docs/test-guide.md): commands,
prerequisites, expected outcomes and what each result does not prove.

## Program development boards from the browser

The [GitHub Pages hub](https://dynamicdevices.github.io/pqc-testing/) includes a
per-board/profile **Program latest** matrix using Web Serial. Each available
image links to its exact source revision, compiled configuration, build manifest
and CI run. A failed, pending, stale or unavailable build cannot silently fall
back to an older image. See [installer details](docs/browser-firmware.md), including
supported browsers, development-board/data-loss warnings and the unavailable
D1 mini package. A verified flash is not a hardware or PQC-TLS test pass.

## Full live suite from the static page

The home page includes **Run all 25 strict protocol checks**: the complete
HTTPQ/MQTTQ/WSS suite with ML-DSA-65 authentication. No ECDSA fallback.
Results explain each positive/negative control and show protocol and verified
public certificate evidence. These tests run on the lab server, over loopback
with the public hostname verified—not inside the visitor's browser or across
the external network. The existing browser delivery checks remain separate.
Firmware compilation/flashing is not part of this network suite.

The fixed API accepts no targets or commands, keeps private credentials on the
server, and limits concurrency, request rate and worker lifetime. Busy/error/
timeout results are not passes. See [API reproduction and security limits](docs/live-suite.md).
The [Cheerlights lab](https://dynamicdevices.github.io/pqc-testing/cheerlights/)
is a shared-colour experiment inspired by AndySC's Christmas tree: CheerLights
meets Post-Quantum Crypto. It uses a default public demo login; everyone
subscribed to our strict PQC broker's `cheerlights` topic can receive changes.
It does not change worldwide CheerLights or automatically control Andy's tree.
See the [maker's guide](docs/cheerlights.md) for simple page instructions,
subscriber/publisher commands, public credentials and what each check proves.

## Strict protocol CLI

```sh
python3 protocol_tests.py --host mqtt.dynamicdevices.co.uk \
  --cafile /absolute/path/outside/repository/lab-ca.pem \
  --password-file /absolute/path/outside/repository/mqtt-password.txt
```

Get the independently verified public lab CA and restricted test login from the
operator; keep the password outside the repository in a private file. Python
ssl and OpenSSL CLI both need3.5+. No pip dependencies or Zephyr SDK are needed.
The strict page uses8090/8891 with transient operator-entered MQTT credentials.
`protocol_tests.py` is not a browser driver; it tests HTTPQ and MQTTQ protocols.

## Explicit legacy ECDSA comparison (not strict acceptance)

Open the [GitHub Pages test hub](https://dynamicdevices.github.io/pqc-testing/)
or the [lab-hosted copy](https://mqtt.dynamicdevices.co.uk:8091/).
The legacy lab-hosted comparison page connects to HTTPS8091/WSS8892 with
classical ECDSA authentication. It does NOT meet our strict requirement.
The main GitHub hub no longer uses those listeners as a compatibility fallback.

The **deliberately public** login is `pqc-demo` / `public-pqc-demo`.
On the legacy browser-test broker it is limited to `lab/browser/pqc-demo/#`.
The strict broker now also accepts this public login for that demo subtree and
the exact shared `cheerlights` topic. Anyone can read or inject demo messages:
never send secrets, personal data or production traffic. Legacy comparison runs
use unique topics; the CheerLights page deliberately shares a single topic.
Both use bounded timeouts and no retained publication. Private accounts and
strict TLS policy are unchanged.

Shared CheerLights acceptance, **4 December 2026, 12:43 GMT**:

```text
PASS  MQTT sender → two subscribers (raw MQTT + WebSocket MQTT)
PASS  WebSocket sender → two subscribers (raw MQTT + WebSocket MQTT)
PASS  Public login: bad password rejected on both strict ports
PASS  Public login: forbidden topic rejected on both strict ports
PASS  Public login: documented demo subtree works on both strict ports
PASS  Existing strict HTTPS/MQTT/WSS suite: 25/25
```

These are real clients on the lab server's loopback interface, with public
hostname and CA verification—not a browser compatibility or physical-light
result. TLS1.3/X25519MLKEM768/ML-DSA-65 remained required, including classical
negative controls. [Setup and result meanings](docs/cheerlights.md).

For explained, coloured protocol/certificate and application checks:

```sh
python3 protocol_tests.py --comparison-ecdsa
```

No pip dependencies or private password are needed. Both Python's TLS library
and the OpenSSL CLI require OpenSSL3.5+; use `--cafile /path/to/public-ca-bundle.pem`
if your system CA bundle is not found. Use `--json` for structured output.

```text
Public browser profile, 4 December 2026: 17 PASS | 0 FAIL | 0 ERROR
HTTPS :8091       TLS1.3 / X25519MLKEM768 / public-CA ECDSA / HTTP200
WSS :8892 /mqtt   HTTP101 / mqtt / MQTT5 / QoS1 / exact message delivered
Negative checks  classical-only exchange, TLS1.2, wrong name, untrusted CA,
                 bad/empty credentials, private/other-lab/system publication
```

This profile requires **hybrid PQC key exchange but classical ECDSA authentication**.
It is not the fully PQC-authenticated strict profile below. Browser JavaScript
cannot inspect TLS negotiation; a browser PASS proves delivery under normal
browser trust, while the Python runner independently observes TLS/group evidence.
See [browser setup and limitations](docs/browser-tests.md) and
[dated results](docs/testing-results.md).

## ESP8266 D1 mini experiment

The [D1 mini hybrid-HTTPS prototype](docs/esp8266-d1mini.md) targets the ESP8266
with ESP8266_RTOS_SDK and wolfSSL, separately from the ESP32/Zephyr work.
It is build-only until physical-device TLS, RAM/stack and watchdog evidence is
collected. ML-DSA certificate authentication is not implemented or proved.

## Test the running HTTPS and MQTT servers

Run the explained 25-test table against an authorised lab:

```sh
python3 server_test.py --host mqtt.example.test \
  --https-port 8090 --mqtt-port 8890 --wss-port 8891 \
  --cafile /path/to/lab-ca.pem --password-file /path/to/mqtt-password.txt
```

For our running lab, use `mqtt.dynamicdevices.co.uk` as the host. Obtain its
public CA and test password from the operator; keep credentials outside this
repository. Python's TLS library and the OpenSSL CLI both need OpenSSL3.5+.
No pip dependencies are required for this runner.

Results explain PQC negotiation, real HTTPS/MQTT delivery, classical-only
rejection, trust/name validation and MQTT authentication/ACLs. Network/setup
errors never count as successful rejection. See [server-test instructions and
result meanings](docs/server-tests.md), including prerequisites and exit codes.

## Example live test output

The **25-check public run on 3 December 2026 passed in full**, including the
new direct Mosquitto WSS endpoint `wss://mqtt.dynamicdevices.co.uk:8891/mqtt`.
TLS terminates at Mosquitto, not a proxy or HTTP-to-MQTT adapter.
Read the [complete dated results](docs/testing-results.md), including all25checks,
protocol/certificate evidence and the separate browser trust limitation, or the
[full terminal report](docs/results/2026-12-03-server-tests.txt).

| Endpoint | Application check | Required TLS profile |
| --- | --- | --- |
| HTTPS 8090 | HTTP 200 and lab page | TLS 1.3, X25519MLKEM768, ML-DSA-65 |
| MQTTS 8890 | MQTT 5, QoS 1 exact delivery | Same |
| WSS 8891 `/mqtt` | HTTP 101, `mqtt` subprotocol, MQTT 5 QoS 1 exact delivery | Same |

```text
25 PASS | 0 FAIL | 0 ERROR

WebSocket tests (MQTT over PQC WSS) :8891
  Protocol: WSS / HTTP101 / mqtt subprotocol / MQTT 5 / QoS 1 / exact payload delivered
  Transport: TLSv1.3
  Hybrid group: X25519MLKEM768
  TLS authentication: mldsa65
  Certificate algorithms: key ML-DSA-65; signature ML-DSA-65
  Trust: CA chain and hostname verified against supplied lab CA

PASS  WSS PQC TLS
PASS  WSS reject classical group
PASS  WSS reject classical signature
PASS  WSS reject TLS1.2
PASS  WSS reject wrong name
PASS  WSS reject untrusted CA
PASS  WSS MQTT publish/subscribe
PASS  WSS MQTT reject bad password
PASS  WSS MQTT reject forbidden topic
```

A negative PASS means the expected rejection was observed, not a connection
failure. These results prove the OpenSSL/Python client path. Browser support
for hybrid key exchange alone is insufficient: this lab also requires
ML-DSA-65 certificate authentication and explicit trust in its CA.
See [native WSS setup and limitations](docs/mqtt-wss.md).

### Earlier HTTPS/MQTTS report

Captured on **3 December 2026** against the Dynamic Devices lab: **16 passed,
0 failed, 0 errors**. Timings and certificate lifetime below are a snapshot,
not current monitoring. Interactive terminals colour PASS green, FAIL red and
ERROR amber; this Markdown example is plain text. Use `--color always` to
force terminal colour or `--color never` to disable it.

<details>
<summary>Show the full report, including protocols and verified certificate details</summary>

```text
PQC SERVER CHECK
────────────────────────────────────────────────────────────────────────────────────────────────────
16 PASS | 0 FAIL | 0 ERROR
  Server: mqtt.dynamicdevices.co.uk
  Client CLI: OpenSSL 3.5.5 27 Jan 2026 (Library: OpenSSL 3.5.5 27 Jan 2026)
  Python TLS: OpenSSL 3.5.5 27 Jan 2026

HTTPS :8090
────────────────────────────────────────────────────────────────────────────────────────────────────
  Protocol: HTTP/1.1 / HTTP 200
  Transport: TLSv1.3
  Hybrid group: X25519MLKEM768
  TLS authentication: mldsa65
  Cipher: TLS_AES_256_GCM_SHA384
  Certificate subject: commonName=mqtt.dynamicdevices.co.uk
  Issued by: commonName=Dynamic Devices PQC Test CA
  DNS / SAN: DNS:mqtt.dynamicdevices.co.uk
  Certificate algorithms: key ML-DSA-65; signature ML-DSA-65
  Valid from: Dec  3 14:39:22 2026 GMT
  Expires: Jan  2 14:39:22 2027 GMT (29 full days remaining)
  Leaf SHA256: 91e46ac6a90bd5886b529a1ccd58fe189861673e554b6dae5f50b5210129afc7
  Trust: CA chain and hostname verified against supplied lab CA

RESULT  TEST                                                                                    TIME
PASS    HTTPS PQC TLS                                                                         223 ms
  Observed: TLS1.3; X25519MLKEM768; mldsa65; TLS_AES_256_GCM_SHA384
  Means: Verified hybrid key exchange AND ML-DSA-65 server authentication.

PASS    HTTPS reject classical group                                                          102 ms
  Observed: Expected rejection — Server sent fatal TLS rejection alert
  Means: X25519-only key exchange must fail: no classical-only fallback.

PASS    HTTPS reject classical signature                                                      103 ms
  Observed: Expected rejection — Server sent fatal TLS rejection alert
  Means: RSA-only authentication must fail: ML-DSA-65 capability is required.

PASS    HTTPS reject TLS1.2                                                                   111 ms
  Observed: Expected rejection — Server sent fatal TLS rejection alert
  Means: Older TLS protocol must fail: this listener requires TLS1.3.

PASS    HTTPS reject wrong name                                                               101 ms
  Observed: Expected rejection — Certificate verification rejected (code 62)
  Means: Client must reject a certificate for another DNS name.

PASS    HTTPS reject untrusted CA                                                             106 ms
  Observed: Expected rejection — Certificate verification rejected (code 19)
  Means: Client with an empty trust store must reject the lab chain.

PASS    HTTPS page                                                                            255 ms
  Observed: HTTP 200; page matched; group 0x11ec; leaf SHA256 91e46ac6a90bd588…; expires Jan  2
    14:39:22 2027 GMT
  Means: A verified Python TLS connection transfers the expected lab page.


MQTTS / MQTT :8890
────────────────────────────────────────────────────────────────────────────────────────────────────
  Protocol: MQTT 5 / QoS 1 / exact payload delivered
  Transport: TLSv1.3
  Hybrid group: X25519MLKEM768
  TLS authentication: mldsa65
  Cipher: TLS_AES_256_GCM_SHA384
  Certificate: Same verified leaf as HTTPS :8090

RESULT  TEST                                                                                    TIME
PASS    MQTTS PQC TLS                                                                         202 ms
  Observed: TLS1.3; X25519MLKEM768; mldsa65; TLS_AES_256_GCM_SHA384
  Means: Verified hybrid key exchange AND ML-DSA-65 server authentication.

PASS    MQTTS reject classical group                                                          101 ms
  Observed: Expected rejection — Server sent fatal TLS rejection alert
  Means: X25519-only key exchange must fail: no classical-only fallback.

PASS    MQTTS reject classical signature                                                       91 ms
  Observed: Expected rejection — Server sent fatal TLS rejection alert
  Means: RSA-only authentication must fail: ML-DSA-65 capability is required.

PASS    MQTTS reject TLS1.2                                                                   108 ms
  Observed: Expected rejection — Server sent fatal TLS rejection alert
  Means: Older TLS protocol must fail: this listener requires TLS1.3.

PASS    MQTTS reject wrong name                                                               116 ms
  Observed: Expected rejection — Certificate verification rejected (code 62)
  Means: Client must reject a certificate for another DNS name.

PASS    MQTTS reject untrusted CA                                                             106 ms
  Observed: Expected rejection — Certificate verification rejected (code 19)
  Means: Client with an empty trust store must reject the lab chain.

PASS    MQTT publish/subscribe                                                                604 ms
  Observed: MQTT5; QoS1; 58 bytes delivered exactly; group 0x11ec
  Means: Real authenticated delivery, not merely a successful TLS handshake.

PASS    MQTT reject bad password                                                              227 ms
  Observed: Expected rejection — CONNACK 0x87: bad credentials/not authorised
  Means: TLS encryption does not replace MQTT authentication.

PASS    MQTT reject forbidden topic                                                           357 ms
  Observed: Expected rejection — PUBACK 0x87: Not authorised
  Means: Test user may publish to lab/#, not arbitrary broker topics.


HOW TO READ THIS
────────────────────────────────────────────────────────────────────────────────────────────────────

PASS on a rejection test means the unwanted connection was refused for the expected reason.
FAIL means the expected behaviour was not observed.
ERROR means no security conclusion: fix client setup/network and rerun.
These tests are not a compliance certificate.
```

</details>

## What has been tested

The following results come from the original local experiments. Ported-source
validation is recorded separately; do not assume the whole matrix has been rerun.

| Area | Observed result | Remaining work |
| --- | --- | --- |
| Firmware signatures | ML-DSA-44 cross-build for nRF52840; bidirectional signature interoperability with OpenSSL; ARM emulation accepts valid firmware and rejects eight invalid cases | Physical-device measurements and boot/update integration |
| HTTPS | Loopback and deployed TLS1.3 with X25519MLKEM768; real verified HTTPS transfer and negative controls | Zephyr networking client |
| Certificates | Host TLS with ML-DSA-65 CA and server certificates; strict hybrid key exchange; classical-only key exchange and signature capabilities rejected | Embedded TLS compatibility and deployment |
| MQTTS | Deployed Mosquitto: verified PQC TLS, authenticated MQTT5 QoS1 publish/subscribe; bad password, forbidden topic and classical-only clients rejected | Zephyr networking client |
| Zephyr native simulator | Zephyr4.4.2 application with host OpenSSL3.5.5: 10 live HTTPS/MQTT and rejection checks pass | Embedded TLS provider and physical-board measurements; host TLS is not an MCU result |

Hybrid key exchange is not the same as a post-quantum certificate signature.
The initial HTTPS tests used classical ECDSA certificates. The separate
certificate experiment used ML-DSA-65 signatures. Neither result proves that
Zephyr's TLS stack supports those combinations.

## Strict test server

A separate lightweight container hosts Mosquitto and a static HTTPS server.
The tested public ports are **8890 for MQTTS** and **8090 for HTTPS**. The
Python runner checks an existing deployment; it does not provision servers.

The strict test profile is TLS 1.3, X25519MLKEM768 key exchange and ML-DSA-65
server authentication, without classical-only fallback. A passing test must
observe the negotiated group and signature, perform a real MQTT exchange or
HTTPS transfer, and prove that classical-only clients fail.

Use a private laboratory CA and hostname-specific server certificate, with SAN,
serverAuth EKU, digitalSignature key usage and CA:false for the leaf. The public
examples will use `mqtt.example.test`. Keep all private keys and credentials
outside the repository. Lab certificates are not publicly trusted browser
certificates or a production PKI recommendation.

The deployed web server is **Nginx**. The dated package versions, verified
service sandbox, runtime-directory fix and restart checks are captured in
[server hardening](docs/server-hardening.md), without private infrastructure
identifiers, credentials or deployment logs.

## Run the Zephyr simulator

See [the simulator setup guide](docs/zephyr-simulator.md) for a fresh Linux
installation, build commands, server credentials, expected output and ESP32 /
ESP8266 limitations.

```sh
python simulator_test.py \
  --host mqtt.example.test \
  --cafile /path/outside/repository/lab-ca.pem \
  --password-file /path/outside/repository/mqtt-password.txt
```

On 3 December 2026, the pinned Zephyr 4.4.2 `native_sim/native/64` application
passed **10/10 live HTTPS/MQTTS checks** against the deployed lab. Its TLS
backend is **host OpenSSL 3.5.5**, not Zephyr Mbed TLS. Zephyr application code
performs the HTTP/MQTT exchanges; this does **not** prove embedded PQC TLS or
an ESP32 hardware port. The current strict Python server runner has 25 checks;
the simulator's smaller ten-check matrix is documented separately.

## ESP32 CI test images

[The self-hosted ESP32 build guide](docs/esp32-images.md) describes the six-image
matrix, artifact downloads, checksums, development-board flashing and serial
results. It uses the existing DD organisation runner, never GitHub-hosted CI.
Baseline and ML-DSA-44 signature verification images are **not embedded PQC
HTTPS/MQTTS clients**. Build success and actual hardware execution are recorded
separately; no physical-board run is implied by a downloadable image.

## Remaining work

Complete ported-source publication, then integrate and measure a Zephyr
embedded-TLS networking client. The host-offloaded simulator above is available
now; on-device PQC TLS, ESP32 memory/timing measurements and a suitable embedded
TLS provider remain unfinished. Do not copy
private infrastructure records or raw local logs into the public package.

The local experiments used OpenSSL 3.5.5, Zephyr 4.4.2 at commit
`dccb09599635bdff17633fa7e9dab014b91dce90`, and the Dilithium reference
implementation at commit `d35ba3fe5449bee3e6d43e1f296c3ca818bd36be`.
These are experiment identities, not a blanket recommendation to deploy those
versions without checking current support and advisories.

## Licence

Our original code and documentation are licensed under the [MIT licence](LICENSE).
Third-party components retain their own licences; see [THIRD_PARTY.md](THIRD_PARTY.md).

Assisted-by: Briar
