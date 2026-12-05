# Documentation: choose your route

Start with [what each test shows](test-guide.md). Running a client, hosting a
lab, building firmware and reviewing evidence have different prerequisites.

| Goal | Guide | Important boundary |
| --- | --- | --- |
| Use the live website | [Browser checks](browser-tests.md) and [compatibility](browser-compatibility.md) | Server-run results are not your browser's TLS results. |
| Test HTTPS/MQTTS/WSS yourself | [Protocol guide](test-guide.md) and [runner details](server-tests.md) | Python ssl and CLI OpenSSL 3.5+, verified CA, operator test account. No SDK/pip setup. |
| Join CheerLightsQ | [Maker's guide](cheerlights.md) and [experimental ESP32 client](../firmware/cheerlightsq/README.md) | Public colour channel, not worldwide CheerLights; device TLS support still matters. |
| Build Mac SSH tools | [SSH guide](../examples/oqs-ssh/README.md) | Build-only script; key, trust and login steps separate. scp transfers still need validation. |
| Run Zephyr application code | [Native simulator](zephyr-simulator.md) | Linux with pinned tools; host OpenSSL is not embedded MCU TLS. |
| Flash test firmware | [ESP32 builds](esp32-images.md) and [browser installer](browser-firmware.md) | Exact development board; existing firmware is overwritten. Current images test boot/signatures. |
| Explore a smaller MCU | [ESP8266 D1 mini](esp8266-d1mini.md) | Limited prototype; no proved full PQC authentication or physical-device acceptance. |
| Reproduce signatures/loopback tests | [Local experiments](reproduce.md) | SDK/workspace for firmware; certificate-only experiment needs no SDK. |
| Host a lab | [Docker setup](../examples/andysc/README.md) | Localhost by default; exposure and CA trust are separate operator steps. |
| Integrate Andy's website | [AJAX adapter](andysc-webhook.md) | HTTP-to-MQTT path, not end-to-end browser MQTT. |

## Server details

- [Direct MQTT-over-WebSockets](mqtt-wss.md): Mosquitto TLS listener and direct-path evidence.
- [Live test API](live-suite.md): fixed server-side suite, limits and execution location.
- [Server hardening](server-hardening.md): dated observations, not current security clearance.

## Evidence and maintenance

- [Dated results](testing-results.md) and [full 3 December terminal report](results/2026-12-03-server-tests.txt).
- [SBOM/CBOM guide](inventories.md): artifact identities, regeneration and coverage.
- [Browser/WebAssembly feasibility](test-guide.md#browser-and-webassembly-simulations): no claimed working integration here.
- [Repository map and maintenance](repository-map.md) and [contribution rules](../CONTRIBUTING.md).

PASS applies to the stated assertion, environment and run. FAIL means its
expected outcome was not observed. ERROR means setup/transport failed, not
that the server correctly rejected a weak client. PARTIAL and skipped or
unavailable checks are not complete acceptance. Keep dates, artifact identities,
client versions and execution locations with results. Preserve historical
evidence rather than rewriting it as a new run.

Original docs are MIT licensed. Assisted-by: Briar.
