# Run Zephyr application tests against the PQC lab

This targets a real **Zephyr 4.5.0 native simulator** application on 64-bit Linux.
The recorded live results below used 4.4.2; they are not a 4.5.0 test pass.
Its C application fetches the HTTPS page and speaks MQTT5. A small, explicitly
host-only backend uses Linux sockets and OpenSSL for TLS. No root privileges,
TAP devices, host firewall changes, emulated network setup or hardware are needed.

**This is host TLS offload, not PQC support in Zephyr's embedded TLS stack.**
It tests the application/server integration and rejection policy. It does not
measure MCU RAM, flash or handshake time, use Zephyr's HTTP/MQTT client libraries,
or establish that the same TLS implementation runs on an ESP32.

## 1. Install build dependencies

Use a 64-bit Linux development environment with Git, CMake, Ninja, a host C
compiler, pkg-config, Python 3, venv support, devicetree compiler, and the normal
[Zephyr host dependencies](https://docs.zephyrproject.org/latest/develop/getting_started/index.html).
The machine needs **OpenSSL 3.5+ development headers and shared libraries**,
not just an updated `openssl` executable. Install supported packages through
your distribution's normal mechanism. Do not replace system libraries by hand.

Check the installed library/development versions:

```sh
openssl version
pkg-config --modversion openssl
cc --version
cmake --version
ninja --version
```

Both OpenSSL checks must show 3.5 or newer, with X25519MLKEM768 and ML-DSA-65
enabled. If the distribution is older, use a suitably isolated development
environment with current packages. The simulator uses `ZEPHYR_TOOLCHAIN_VARIANT=host`;
the Zephyr cross-compilation SDK is **not required for this simulator**.
Unlike `server_test.py`, Python's own ssl module need not support PQC here:
TLS runs in the simulator's linked host C library.

## 2. Create the pinned workspace

From an empty parent directory:

```sh
git clone https://github.com/DynamicDevices/pqc-testing.git
python3 -m venv pqc-testing/.venv
. pqc-testing/.venv/bin/activate
python -m pip install -r pqc-testing/requirements.txt
west init -l pqc-testing
west update
python -m pip install -r zephyr/scripts/requirements.txt
export PQC_ZEPHYR_WORKSPACE="$PWD"
cd pqc-testing
```

`west.yml` pins Zephyr to `41d10b59730406bbab4ca9f1fbbe9e96aafb4966` (v4.5.0).
The runner refuses another revision. An existing workspace at that pin is also
usable: set `PQC_ZEPHYR_WORKSPACE` to its parent directory and activate a Python
environment with Zephyr's build dependencies installed. Set `PQC_GIT` to a Git
wrapper if your local policy requires one. The separately cloned Dilithium
reference and ARM firmware fixtures used by other experiments are **not needed**.

## 3. Build without contacting any server

```sh
python simulator_test.py --build-only
```

The selected board is `native_sim/native/64`. The binary is
`build-simulator/zephyr/zephyr.exe`; build output is in
`build-simulator/build.log`. The CMake configuration deliberately rejects
hardware targets: the host OpenSSL backend must not be mistaken for firmware.

## 4. Obtain public trust and private test credentials

Ask the lab operator for the **public CA certificate** and a test-account
password. Keep both files outside the checkout; keep the password mode0600.
Never obtain the CA by trusting an unverified connection to the server under
test. Neither the CA private key nor a client private key is needed.

The server certificate's DNS SAN must match the supplied hostname. Use a DNS
name without `https://`, paths or a port suffix. Test DNS/network access to the
operator's chosen host and ports before interpreting TLS failures.

The test account needs read/write access to `lab/#`, but no access to
`forbidden/#`. Only test an authorised disposable lab: this application publishes
a small message on a random `lab/pqc-sim/…` topic and deliberately tries a
forbidden publish and a bad password. It does not retain messages.

## 5. Run HTTPS and MQTTS checks

```sh
python simulator_test.py \
  --host mqtt.example.test \
  --https-port 8090 \
  --mqtt-port 8890 \
  --cafile /absolute/path/outside/repository/lab-ca.pem \
  --username pqc-test \
  --password-file /absolute/path/outside/repository/mqtt-password.txt
```

For the DD running lab, use `mqtt.dynamicdevices.co.uk` instead of
`mqtt.example.test`, with the independently supplied CA and test password.
The ports are **HTTPS8090 and MQTTS8890**, not plaintext HTTP/MQTT.
The initial server certificate expires **2 January 2027, 14:39:22 UTC**;
an expired certificate must fail, not be bypassed.

The default command configures/builds incrementally, then runs the binary once.
Use `--no-build` only to rerun an already built local binary. Individual socket
operations have eight-second limits; the runner terminates a run exceeding
150 seconds. No background watcher or polling service is started.

The password is read from its file, not supplied in a command-line argument.
The simulator requires a regular password file with no group/other access.
Results contain no password and are saved to `build-simulator/results.json`.
Do not commit generated files or raw local logs.

## Expected results and meaning

Observed on 3 December 2026: Zephyr4.4.2, host OpenSSL3.5.5, 10/10 live checks.

```text
Zephyr application tests; TLS is HOST OFFLOAD, not embedded TLS
TLS backend: host OpenSSL 3.5.5 ... (NOT Zephyr Mbed TLS)
Verified TLS1.3 | TLS_AES_256_GCM_SHA384 | X25519MLKEM768 | ML-DSA-65 | CA and hostname verified
SIM_RESULT PASS https-pqc-transfer
SIM_RESULT PASS mqtt-pqc-round-trip
SIM_RESULT PASS mqtt-bad-password
SIM_RESULT PASS mqtt-forbidden-publish
SIM_RESULT PASS https-classical-group
SIM_RESULT PASS https-classical-signature
SIM_RESULT PASS https-tls12
SIM_RESULT PASS mqtt-classical-group
SIM_RESULT PASS mqtt-classical-signature
SIM_RESULT PASS mqtt-tls12
SIM_SUMMARY PASS=10 FAIL=0 ERROR=0
```

Repeated verified-connection lines have been omitted above. A positive connection
requires TLS1.3, the actual negotiated X25519MLKEM768 group, an ML-DSA-65 peer
key and handshake signature, and successful CA-chain/hostname verification.

| Check | What a pass establishes |
| --- | --- |
| HTTPS transfer | Verified PQC TLS; HTTP200; expected `PQC lab: TLS 1.3` page |
| MQTT round trip | Verified PQC TLS; authenticated MQTT5; QoS1 subscription and exact sent payload received; publication acknowledged |
| Bad password | MQTT CONNACK bad-credentials/not-authorised reason, after verified TLS |
| Forbidden publish | MQTT5 PUBACK Not authorised (0x87) |
| Classical group, each service | X25519-only key exchange receives an explicit server TLS refusal |
| Classical signature, each service | RSA/ECDSA-only authentication receives an explicit server TLS refusal |
| TLS1.2, each service | The obsolete-for-this-lab TLS version receives an explicit server TLS refusal |

**PASS on a negative test means refusal was expected.** Network/setup/certificate
errors do not count as a successful rejection. FAIL means the expected application
behaviour was not observed, or an unwanted TLS connection was accepted. ERROR
means no security conclusion. Exit codes:0 all pass,1 behaviour failure,2 error.
Missing, duplicate or inconsistent result lines also produce an error.

The separate [strict Python protocol runner](server-tests.md) has 25 tests, including wrong
hostname and untrusted-CA negatives absent from this ten-check simulator matrix.
Run both when validating a server. Neither is a compliance certificate.

## Troubleshooting

- Build fails: inspect `build-simulator/build.log`; check the pinned checkout,
  host compiler, Python environment, pkg-config, and OpenSSL development package.
- TLS errors: check CA, DNS name, certificate validity, clock and reachability;
  ensure the loaded OpenSSL library supports both required PQC algorithms.
- Unexpected results after editing C: rebuild; do not use `--no-build`.
- MQTT failures: check the lab account and `lab/#` versus `forbidden/#` ACLs.
  A listening port or TLS handshake alone is not an MQTT pass.

## ESP32 and ESP8266 feasibility

This assessment is for the pinned Zephyr source, not a physical-board result.

| Target | Zephyr support in this pin | Can this simulator prove hardware PQC? |
| --- | --- | --- |
| ESP32, ESP32-S3, ESP32-C3 | Board definitions exist | No. Native host backend must be replaced with a supported embedded TLS provider |
| ESP8266 | No application board/SoC target found | No. ESP8266 shield/AT-modem support runs Zephyr on a different MCU, not on the ESP8266 |

**Recommendation: start a later hardware trial with ESP32-S3 and PSRAM.** Its
extra memory is useful headroom, not proof the handshake fits or that sensitive
buffers can safely use external RAM. Exact module, flash/PSRAM, entropy, watchdog,
network-driver support and usable heap/stack need checking before choosing buffers.
No ESP32 build or physical-board run is claimed here.

The pinned Mbed TLS4.1.0 TLS implementation does not supply the required
X25519MLKEM768/ML-DSA-65 TLS profile. Experimental PSA ML-DSA support is a
cryptographic primitive, not evidence that certificate parsing and TLS negotiation
support it. A maintained embedded TLS integration must demonstrate **both** hybrid
key exchange and ML-DSA-65 certificate/handshake verification before hardware
positive tests can pass. Do not weaken the server or substitute classical
certificates just to make a demonstration connect.

Next hardware work is to select and pin that provider, replace `tls_host.c`, port
transport/credentials to Zephyr facilities, then cross-build and measure flash,
peak heap/stack, certificate buffers, handshake time, entropy and watchdog behaviour
on the actual board. Preserve the same positive and negative controls. An ESP8266
experiment would be a separate non-Zephyr port with tight resources, not a board
selection switch for this application.

Primary source anchors, pinned to the tested Zephyr revision:

- [ESP32 boards](https://github.com/zephyrproject-rtos/zephyr/tree/41d10b59730406bbab4ca9f1fbbe9e96aafb4966/boards/espressif)
- [ESP8266 modem shields](https://github.com/zephyrproject-rtos/zephyr/tree/41d10b59730406bbab4ca9f1fbbe9e96aafb4966/boards/shields/esp_8266)
- [Mbed TLS / PSA Kconfig](https://github.com/zephyrproject-rtos/zephyr/blob/41d10b59730406bbab4ca9f1fbbe9e96aafb4966/modules/mbedtls/Kconfig.tf-psa-crypto)

Assisted-by: Briar
