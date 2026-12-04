# ESP8266 D1 mini: experimental hybrid HTTPS client

Target: LOLIN D1 mini, ESP8266EX, **4 MB flash**. This is separate from the
ESP32/Zephyr work: no Zephyr target, ESP-IDF firmware or ESP32 binary is reused.
The chip's approximately 50 KB station-mode heap/data budget is not 4 MB RAM.

## First milestone and present limits

The first experiment is a **direct device-to-server** connection to
`https://mqtt.dynamicdevices.co.uk:8091/`: TLS 1.3, the final X25519MLKEM768
group (4588), and ordinary public-CA ECDSA server authentication. It requests
the real page, checks HTTP 200, bounded Content-Length framing and a `PQC` body
marker, and reports the negotiated group, version, cipher and memory watermarks.
The body marker is an application-delivery check, not an attestation mechanism.

Source preparation, host parser tests and a cross-build are **not device
interoperability, peak-memory or watchdog acceptance**. No board has been
flashed or run by this work. MQTTS/WSS and strict ML-DSA-65 authentication on
8090/8890/8891 are not implemented here. A signature-only test, desktop TLS
connection or proxy does not establish direct ESP8266 PQC TLS support.

## Dependencies and deliberate configuration

The builder pins:

* [ESP8266_RTOS_SDK v3.4](https://github.com/espressif/ESP8266_RTOS_SDK/tree/89a3f254b63819035f65d9c5dcdae8864f1a6a8a),
  commit `89a3f254b63819035f65d9c5dcdae8864f1a6a8a`.
* [wolfSSL v5.9.4-stable](https://github.com/wolfSSL/wolfssl/tree/3c5eead44904df64e6a5a1f4ebdce377d35a849a),
  commit `3c5eead44904df64e6a5a1f4ebdce377d35a849a`.
* Espressif GCC 8.4.0, esp-2020r3, x86-64 Linux toolchain, SHA-256
  `0a1804b5e2231c6db8b72af6bc2a0f9a5b6994cfba29956d412651109f13fe7e`,
  matching that SDK's `tools/tools.json`.

The SDK's bundled Mbed TLS 2.16.5 and Arduino's TLS1.2 BearSSL are not used for
the application TLS connection. The project uses wolfSSL's generic software
path with application I/O and an SDK RNG seed callback, rather than inheriting
Espressif defaults which disable Curve25519/ML-KEM-768 in some configurations.
Only ML-KEM-768 is enabled; key generation uses the small-memory path. The TLS
client needs key generation and decapsulation, not encapsulation. No legacy
Kyber group IDs, standalone KEM fallback or permissive certificate callbacks.

`main/trust-anchor.pem` is the public
[ISRG Root X2](https://letsencrypt.org/certs/isrg-root-x2.pem), SHA-256 of the
PEM file `a13d881e11fe6df181b53841f9fa738a2d7ca9ae7be3d53c866f722b4242b013`.
The observed 8091 chain can terminate at this ECDSA root even though the server
also sends an RSA-cross-signed X2 certificate. Actual wolfSSL path construction
on the target remains a test, not an assumption of compatibility. A changed
public CA chain may need an independently reviewed trust-anchor update.

The old SDK/toolchain and isolated Ubuntu20.04/Python3.8 build environment are
maintenance liabilities. Container/toolchain pins do not establish security,
fully reproducible builds or a supported production platform; installed distro
packages are not individually pinned. No host packages, runner service changes,
local firmware builds or hosted runners are permitted. SDK portability failures
must be diagnosed; never disable verification or watchdogs to obtain a pass.

Original adapter sources remain MIT. wolfSSL is separately GPLv3-or-later or
commercially licensed; a linked experimental image is **not MIT-only**.
Retain wolfSSL's licence/source obligations when distributing it. The SDK and
toolchain retain their own upstream licences, including component-specific
terms for binary-only libraries. Public firmware distribution is withheld until
the combined-image licence compatibility and corresponding-source package are
reviewed; CI uploads only memory/evidence files. This is not a product licensing
or compliance approval.

## Build and evidence

The `ESP8266 D1 mini prototype` workflow runs on own-repository PRs touching
these files. Both the outer builder and container independently check the
authenticated GitHub job assignment through `ci_runner.py`. Only the existing
registered DD organisation executor is admitted; absence/mismatch is fatal.
This is a procedural location guard, not a claim that job code is contained
against a compromised runner. Never emulate its environment to build locally.

Docker package layers and verified upstream downloads use persistent
runner-local caches. A job re-extracts the checksum-verified compiler into its
isolated workspace and checks cached source commit/cleanliness. Jobs sharing
that mutable cache are serialized. The 45-minute enforced deadline includes
cold container/dependency setup and compilation; it is not a measured build ETA.

CI builds ELF/BIN/map and retains the map plus `build-evidence.json`: exact source and dependency
identities, image digest and explicit `build_only=true`, `physical_execution=false`.
The compiler's size/map report describes **static** RAM/flash, not peak use.
Artifacts have no Wi-Fi credentials. There is deliberately no flashing command.

Host-only regression:

```sh
python3 -m unittest discover -s tests -p test_esp8266.py -v
```

This compiles only the portable HTTP parser with the workstation's native C
compiler; it does not compile ESP8266 firmware. Tests cover fragmented headers,
wrong status, missing/duplicate/invalid Content-Length, unsupported transfer
encoding, header limits, archive traversal and refusal of local build paths.

## Future physical test: separate authorisation and provisioning

The image stops with `NOT_CONFIGURED` unless its device-local `pqc_test` NVS
namespace contains `ssid`, `password` and `utc_epoch`. Provisioning tooling is
not included and credentials must never be embedded in CI artifacts. NVS must
not be erased to overcome an error. Empty/unconfigured NVS is expected for a
public image, not a successful TLS test.

Before each cold-boot experiment, a trusted, separately authorised local
procedure must refresh `utc_epoch` to current UTC. Stored time is **not an
authenticated production clock or replay defence**. Certificate date checking
remains enabled. Wi-Fi must be active before SDK hardware RNG use; disconnection
prevents fresh seeding. Provisioning, entropy quality, side channels and a
production time/update strategy still need their own assessment.

On a designated development board, record:

1. Source/image identity, SDK/library versions and reset cause.
2. Before/after handshake free heap, lifetime minimum free heap and task stack
   high-water bytes (the selected SDK's StackType_t is one byte). Include Wi-Fi
   allocations, largest free block/fragmentation if supported, elapsed time,
   repeated-run leaks and watchdog resets. Current logs do not measure energy,
   largest free block or a full per-subsystem heap trace.
3. TLS1.3/X25519MLKEM768 with verified trust/name/date and actual HTTP delivery.
4. Only after a positive baseline, the classical-group, TLS1.2, wrong-name and
   no-trust probes. Each logs its exact error as `REQUIRES_REVIEW`: an OOM,
   network failure or unsupported local configuration is **inconclusive**, not
   a valid server-policy negative. Unexpected TLS success is a failure.

Expired-certificate and malformed-chain fixtures still need controlled
on-target coverage. MQTT authentication/ACL and native WSS delivery negatives
belong to later clients; they cannot be inferred from HTTPS handshake rejection.
An eventual successful 8091 run proves hybrid confidentiality with classical
authentication, **not post-quantum authentication or compliance**.

Assisted-by: Briar
