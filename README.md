# PQC testing

Dynamic Devices' experiments with post-quantum cryptography: HTTPS, MQTT over
TLS and WebSockets, SSH, firmware signatures and Zephyr application tests.
This is a public lab, **not a production-ready security stack or compliance
certification**. A build, flash or signature test is not a PQC network test.

## Start here

| I want to… | Start with | What it shows |
| --- | --- | --- |
| Try the lab without installing tools | [Live test hub](https://dynamicdevices.github.io/pqc-testing/) | Browser connection checks plus the server-run 25-check suite; these are different execution paths. |
| Change a shared light colour | [CheerLightsQ](https://dynamicdevices.github.io/pqc-testing/cheerlights/) | Colour publish/subscribe on our separate lab channel, not worldwide CheerLights. |
| Test from my own computer | [Protocol test guide](docs/test-guide.md) | Strict HTTPS, MQTTS and WSS application exchanges, protocol/certificate details and rejection controls. |
| Run my own server | [Docker lab and AndySC pack](examples/andysc/README.md) | Source-built HTTPS/API, MQTTS and WSS lab, with a separate optional AJAX adapter. |
| Build Mac SSH tools | [SSH page and v9 download](https://dynamicdevices.github.io/pqc-testing/ssh/) · [instructions](examples/oqs-ssh/README.md) | Separate tools; one-time profile enables `ssh pqc-lab` and `scp file.txt pqc-lab:./`. Build generates no keys or connections. |
| Try Zephyr application code | [Native simulator setup](docs/zephyr-simulator.md) | Ten live HTTPS/MQTTS controls using host OpenSSL, **not embedded Zephyr TLS**. |
| Flash an ESP32 test image | [Builds and flashing](docs/esp32-images.md) · [browser installer](docs/browser-firmware.md) | Boot/resource and ML-DSA-44 signature-verification images, **not PQC network clients**. |
| Test an ESP32-S2 Mini | [S2 Mini bring-up](docs/s2mini-pqc.md) | Native USB baseline and ML-DSA-44 verifier; XTVTX hardware/PSRAM unverified; no TLS or KC heater control. |
| Explore ESP8266 feasibility | [D1 mini experiment](docs/esp8266-d1mini.md) | A limited hybrid-HTTPS prototype; no proved ML-DSA certificate authentication or complete PQC acceptance. |
| Review evidence and inventories | [Dated results](docs/testing-results.md) · [SBOM/CBOM guide](docs/inventories.md) | Which artifact was tested or inventoried, and the limits of each claim. |

See the [documentation index](docs/README.md) for all guides and the
[repository map](docs/repository-map.md) for code, tests and maintenance commands.

## Run the strict protocol suite

No Zephyr SDK or pip dependencies are needed. Both Python's `ssl` and the
OpenSSL CLI must use OpenSSL 3.5+; upgrading the CLI alone is not enough.
Get the independently verified lab CA and restricted test-account credentials
from the operator. Keep the password in a private file outside the repository.

```sh
openssl version
python3 -c 'import ssl; print(ssl.OPENSSL_VERSION)'
python3 protocol_tests.py --host mqtt.dynamicdevices.co.uk \
  --cafile /absolute/path/outside/repository/lab-ca.pem \
  --password-file /absolute/path/outside/repository/mqtt-password.txt
```

Add `--username` if the operator gives you a username other than the default
`pqc-test`. `--json` produces structured evidence; `--color always` forces
coloured output. Exit codes: **0** all pass, **1** failed expectation,
**2** setup/transport error. A connection error is not successful rejection.
`protocol_tests.py` is the user-facing entry point; `server_test.py` is its
underlying strict runner, not an additional test suite.

| Listener | Required profile |
| --- | --- |
| HTTPS 8090 | TLS 1.3, X25519MLKEM768, ML-DSA-65 certificate-chain/server authentication |
| MQTTS 8890 | Same TLS profile; MQTT 5/QoS 1 and account/topic controls |
| MQTT over WSS 8891, `/mqtt` | Same TLS profile; direct Mosquitto WebSockets, not an HTTP bridge |
| SSH 8893 | ML-KEM768/X25519 exchange, ML-DSA-65 server **and user** signatures, AES-256-GCM |

HTTPQ, MQTTQ and WSQ are this project's shorthand, not new wire protocols.
Hybrid key exchange is not the same as PQC authentication. The strict profile
has no classical-only fallback. SSH uses direct public keys, not TLS certificates.

### Example recorded output

Excerpt from the **3 December 2026** public run, not a fresh observation:

```text
PQC SERVER CHECK
25 PASS | 0 FAIL | 0 ERROR
  Server: mqtt.dynamicdevices.co.uk
HTTPS :8090
  Protocol: HTTP/1.1 / HTTP 200
  Transport: TLSv1.3
  Hybrid group: X25519MLKEM768
  TLS authentication: mldsa65
  Cipher: TLS_AES_256_GCM_SHA384
```

Read the [full terminal report](docs/results/2026-12-03-server-tests.txt) and
[dated results](docs/testing-results.md) for all checks and certificate evidence.
An old PASS is not a guarantee of current service health.

## Browser and CheerLightsQ expectations

The hub's **Run all 25 strict protocol checks** asks the lab server to run
loopback checks with public-hostname verification. It does not prove that the
visitor's browser or external network negotiated PQC. Browser delivery tests
and actual firmware flashing are separate. See [how the live API works](docs/live-suite.md).

[Browser compatibility](docs/browser-compatibility.md) records exact evidence:
no exact browser/version is verified here for normal CA-validated operation with
both the required exchange and authentication. A manually accepted lab-certificate
exception may allow hobbyist experiments but is not normal CA validation or a
test pass. Independently verify the expected fingerprint first; never disable
checks globally. [Trust and device connection steps](site/cheerlights/connect.html)
cover both the exception and installation of the verified lab CA.

CheerLightsQ has an intentionally public demo login, `pqc-demo` /
`public-pqc-demo`. Anyone can change/read the shared `cheerlights` colour;
never send secrets. That identity is not a general test/admin/SSH account and
does not grant the full protocol suite's topic permissions. See the
[maker's guide](docs/cheerlights.md) for device subscription and publication.
Compatible devices must implement the required TLS/authentication profile.

For an explicitly classical-authentication comparison only:

```sh
python3 protocol_tests.py --comparison-ecdsa
```

This runs 17 HTTPS/WSS controls on 8091/8892 using hybrid exchange but
**classical ECDSA authentication**. It is not strict-profile acceptance and
is never selected as an automatic fallback. See [test meanings](docs/test-guide.md).

## Reproduce, inspect and contribute

- [Docker lab](examples/andysc/README.md): localhost bindings by default; deliberately exposing ports and trusting the lab CA are separate operator steps. The deployed lab's web server is [Nginx](docs/server-hardening.md).
- [AndySC v2 release](https://github.com/DynamicDevices/pqc-testing/releases/tag/andysc-pack-v2-20261204): PDF, source ZIP and review artifacts; no prebuilt registry image.
- [SPDX SBOM](examples/andysc/boms/sbom.spdx.json), [CycloneDX CBOM](examples/andysc/boms/cbom.cdx.json), [acceptance](examples/andysc/boms/acceptance.json) and [provenance](examples/andysc/boms/build-provenance.json): recorded Docker-image evidence, not the live server, SSH, browser or every device. [Read/regenerate inventories](docs/inventories.md).
- [Local signature, emulation and loopback experiments](docs/reproduce.md): pinned dependencies and exact test order. Emulator timing is not physical-MCU performance; signatures are not secure boot or OTA acceptance.
- [Contribution rules](CONTRIBUTING.md): local review and required CI on the DD organisation runner, not Preloop/Sandchest. No hosted-runner substitute, keys, private credentials or raw machine logs.

Offline checks do not contact the lab, build firmware or flash a board:

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q .
node --test tests/*.test.mjs
```

Use Node 24 for the JavaScript tests. The optional official-schema Python test
may skip locally without `jsonschema` and pinned schemas; the required CI has
a separate schema-validation step. See [maintenance instructions](docs/repository-map.md).

## What remains unproved

Embedded Zephyr/ESP32 PQC TLS, complete ESP8266 PQC authentication, physical-board
network acceptance, boot/update integration and browser firmware emulation are
not established by the current signature/build tests. Mac v8's `scp` target,
server SFTP/file transfer and revised Homebrew orchestration still need native/
end-to-end validation. Earlier Intel SSH login/negative/interactive controls
passed; the [SSH guide](examples/oqs-ssh/README.md) gives exact limits.

Original contributions are [MIT licensed](LICENSE). Upstream dependencies keep
their own licences: see [third-party notices](THIRD_PARTY.md).
Assisted-by: Briar.
