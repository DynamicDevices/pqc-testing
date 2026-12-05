# Reproduce the local experiments

These are disposable **loopback-only** tests. They do not deploy a public
broker, change host security controls or access hardware. They are not a
bootloader implementation or a PQC compliance certification.

## Requirements

Use a Linux development environment with Python 3, CMake, Ninja, a host C
compiler, OpenSSL 3.5+ (original run: 3.5.5) and Mosquitto with compatible OpenSSL support for the
MQTTS attempt. The original experiment used Zephyr SDK 1.0.1. Install that SDK
separately following its upstream instructions and set
`ZEPHYR_SDK_INSTALL_DIR` to the actual SDK directory. The harness expects the
SDK's `hosttools/sysroots/x86_64-pokysdk-linux/usr/bin/qemu-system-arm`.

For `transport_test.py`, Python's own `ssl` module must also be linked to an
OpenSSL version supporting X25519MLKEM768; updating the `openssl` command alone
does not update Python. Check both:

```sh
openssl version
python3 -c 'import ssl; print(ssl.OPENSSL_VERSION)'
```

Use an isolated environment. Do not disable AppArmor or another security control
to run these tests. The original local MQTTS attempt stopped at a confinement
denial; this local loopback attempt is distinct from the deployed lab, where
MQTTS now passes. To test that running server instead, use
[the explained live runner](server-tests.md); it needs no SDK or firmware build.

## Source setup

From an empty parent directory:

```sh
git clone https://github.com/DynamicDevices/pqc-testing.git
python3 -m venv pqc-testing/.venv
. pqc-testing/.venv/bin/activate
python -m pip install -r pqc-testing/requirements.txt
west init -l pqc-testing
west update
python -m pip install -r zephyr/scripts/requirements.txt
cd pqc-testing
mkdir -p vendor
git clone https://github.com/pq-crystals/dilithium.git vendor/dilithium
git -C vendor/dilithium checkout --detach d35ba3fe5449bee3e6d43e1f296c3ca818bd36be
export PQC_ZEPHYR_WORKSPACE="$(cd .. && pwd)"
export ZEPHYR_SDK_INSTALL_DIR=/absolute/path/to/your/zephyr-sdk
```

The upstream dependency remains separately licensed. Do not commit `vendor/`,
SDKs, generated results, private keys or local logs. For an existing pinned west
workspace, set `PQC_ZEPHYR_WORKSPACE` to its parent directory instead. The
firmware test refuses unexpected Zephyr/reference revisions or modified
reference source. Set `PQC_GIT` to your approved Git executable or wrapper if
needed; the normal public default is `git`.

## Test order

```sh
python run.py
python firmware_test.py
python transport_test.py --https-only
python certificate_test.py
```

The first two commands cross-build nRF52840 images and run Cortex-M3 emulation;
they do not flash a board. They verify reference/OpenSSL ML-DSA-44 interoperability
and raw firmware signatures. Emulator timings and stack observations are not
measurements on the nRF52840.

The HTTPS-only transport test downloads and checks signed firmware using hybrid
key exchange with **classical ECDSA certificates**. It writes PARTIAL because the
MQTTS portion was not run; this is intentional, not full transport acceptance.

The certificate test is independently runnable with the system Python and a
compatible `openssl` command; it does not need the SDK, west or firmware output.
It generates an ML-DSA-65 lab CA and leaf, proves a strict hybrid TLS/application
exchange, and rejects classical-only key exchange, classical-only signature
capabilities and a wrong hostname. Its hostname defaults to `mqtt.example.test`;
override it with `PQC_TEST_HOSTNAME` (DNS name only). Traffic still goes to
127.0.0.1; the hostname does not direct traffic to an external server.

To attempt both local transport tests:

```sh
python transport_test.py
```

This must pass an actual MQTT publish/subscribe exchange and the negative
controls, not merely start a broker. A startup/configuration failure is not proof
that a classical-only client was correctly rejected.

Results are written under `build-firmware/`, `build-transport/` and
`build-certificate/`; the initial build/emulation summary is `results.json`.
Inspect the top-level status and each individual test. Never reuse an earlier
PASS after a failed invocation. Temporary private keys are removed when the
test context exits; do not interrupt the process with an uncatchable kill and
assume cleanup occurred. Public sample certificates may remain in build output.

## CI scope

`offline-tests` checks Python/JavaScript regressions, source portability, TLS
parsing, fake serial/programming, static artifacts and packaging. It separately
installs a pinned schema validator and validates inventory fixtures against
pinned official schemas. It does not perform live TLS or physical-board tests.

ESP32 and ESP8266 builds run in separate self-hosted organisation workflows;
Pages also has its own workflow. These are not part of this loopback test order,
and build success is not hardware or embedded-network acceptance. See the
[repository map](repository-map.md) for entry points, offline validation and
publication boundaries.

Assisted-by: Briar
