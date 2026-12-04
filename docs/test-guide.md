# Choose a test, run it, understand the result

HTTPQ means HTTPS with this lab's mandatory PQC profile. MQTTQ means MQTT
protected by that profile, over raw TLS or secure WebSockets. These are project
names, not new protocols. Required: TLS1.3, X25519MLKEM768 hybrid key exchange,
ML-DSA-65 handshake authentication and certificate-chain validation. There is
no classical fallback. This is feasibility testing, not certification.

## Start without installing anything

Open the [test hub](https://dynamicdevices.github.io/pqc-testing/).
Read the browser compatibility list first: no exact browser version is yet
verified here for the complete strict profile under normal CA validation.
Use the independently verified lab CA for that result. The separate hobbyist
certificate-exception route is documented on the page; verify the fingerprint
first and record it as an exception, not normal CA validation or a test pass.
Never accept a mismatched certificate or disable checks globally.

| Button | How to run | What a pass shows | What it does not show |
| --- | --- | --- | --- |
| Run all25 strict protocol checks | Click once; wait up to180 seconds. One run globally,60-second cooldown. | The lab server exercised every strict positive/negative check below. | Your browser's negotiation, external network path, MCU TLS or physical hardware. |
| HTTPQ browser test | Obtain independently verified lab CA/trust through the operator; click. | Your browser fetched the expected page from strict8090 under normal verification. | Independent JavaScript inspection of every TLS parameter. |
| MQTTQ browser test | Enter a restricted operator-issued lab login; click. | Your browser connected directly to WSS8891, authenticated, subscribed and received its exact non-retained message. | Raw MQTTS8890 support; this browser test uses MQTT3.1.1/QoS0, not MQTT5/QoS1. |
| CheerLights | Open the subpage, join with its automatic public login, choose a colour and share. Join another page or device first to watch updates. See [maker's guide](cheerlights.md). | A recognised colour arrived on our shared strict-PQC channel; all connected subscribers can receive changes. | Worldwide CheerLights control, Andy's tree, physical LEDs, or verified browser algorithm support. |
| Program latest | Use your own development board/data cable, select the exact board/profile, grant Web Serial permission. | The installer checked source/build/manifest/digest and wrote the selected image. | A hardware/PQC pass. Read the serial output and the image's test purpose separately. |

The API itself is reached over strict HTTPS8090. An unsupported browser may
not even fetch the server-side results. That is reported as unavailable; the
page must never reconnect to an ECDSA listener instead. GitHub Pages' hosting
TLS is separate and is not claimed to authenticate this site with PQC.

## Run the strict protocol checks from Python

No Zephyr SDK or pip dependencies are needed. Both Python ssl and the OpenSSL
CLI must use OpenSSL3.5+:

```sh
openssl version
python3 -c 'import ssl; print(ssl.OPENSSL_VERSION)'
python3 protocol_tests.py --host mqtt.dynamicdevices.co.uk \
  --cafile /absolute/path/outside/repository/lab-ca.pem \
  --password-file /absolute/path/outside/repository/mqtt-password.txt
```

Get the public lab CA and restricted test password from the operator through
an independently verified channel. Keep the password file private (mode0600),
outside the repo. No CA private key is needed. The public CheerLights demo
identity does not grant this suite's full topic permissions; use the operator's
test account. `--json` returns machine-readable evidence;
`--color always` forces coloured terminal output. `server_test.py` remains the
underlying strict runner. Exit0 means all pass,1 a failed expectation,2 a setup/
transport error. Do not reuse an old result after a failed invocation.

## What each of the25 strict checks shows

The following six checks run independently on each of HTTPS8090, MQTTS8890
and WSS8891: **18 checks** total.

| Check on each listener | What must happen | Why it matters |
| --- | --- | --- |
| PQC TLS | Negotiated TLS1.3, X25519MLKEM768 and ML-DSA-65; chain/name verified. | Both key exchange and authentication meet the required profile. |
| Reject classical group | An X25519-only client gets the expected fatal TLS refusal. | No classical-only exchange fallback. |
| Reject classical signature | An RSA-only authentication client gets the expected fatal TLS refusal. | Classical authentication is not accepted. This control does not enumerate every classical signature algorithm. |
| Reject TLS1.2 | The older TLS version receives an explicit server refusal. | The TLS1.3-only policy is enforced. |
| Reject wrong name | The client rejects a certificate for another DNS name. | The client authenticates the intended host. |
| Reject untrusted CA | An empty trust store rejects the chain. | Verification has not been disabled. |

The remaining **seven application checks** are:

| Check | What a pass shows |
| --- | --- |
| HTTPS page | Expected HTTP lab content arrived after verified TLS. |
| MQTT publish/subscribe | Raw MQTTS authenticated, subscribed and returned the exact MQTT5/QoS1 payload. |
| MQTT reject bad password | MQTT explicitly refused the wrong login after TLS. |
| MQTT reject forbidden topic | MQTT PUBACK Not authorised refused publishing outside the permitted lab namespace. |
| WSS MQTT publish/subscribe | Correct HTTP101/mqtt subprotocol, MQTT5/QoS1 and exact message delivery. |
| WSS MQTT reject bad password | WebSocket Upgrade did not bypass broker authentication. |
| WSS MQTT reject forbidden topic | The broker's topic restrictions also apply over WSS. |

For negative tests, **PASS means the expected refusal was observed**. A DNS,
timeout, unsupported local algorithm, CA setup or CORS error is not a successful
negative test. FAIL means the expected behaviour was wrong; ERROR means the test
could not reach a security conclusion. The browser may report UNAVAILABLE when
it cannot call the strict API. Read the observed evidence, not just totals.

## Other test families

Run only in your own approved development/build environment. These commands
are NOT additional tests run by the public API.

| Test | Command / setup | What it shows and important limits |
| --- | --- | --- |
| Offline regressions | `python3 -m unittest discover -s tests -v`; `node --test tests/*.test.mjs` with Node24 | Controlled parser/UI/runner/error-path tests. No real network, device or PQC handshake is implied. |
| Local Zephyr application simulator | Follow [setup](zephyr-simulator.md), then `python3 simulator_test.py --host mqtt.dynamicdevices.co.uk --cafile /absolute/path/lab-ca.pem --password-file /absolute/path/mqtt-password.txt` | Ten live HTTPS/MQTTS checks from Zephyr application code; TLS is HOST OpenSSL, not embedded Zephyr TLS. No WSS or browser emulator is included. |
| Reference signature/emulator baseline | Follow [pinned workspace setup](reproduce.md), then `python3 run.py` | Builds baseline/reference ML-DSA firmware and runs ARM emulation. Not a real MCU timing/RAM result. |
| Raw firmware signatures | After that setup/build, `python3 firmware_test.py` | OpenSSL/reference ML-DSA-44 interoperability and valid/tampered firmware rejection. Not secure boot or OTA. |
| Local transport | After firmware test, `python3 transport_test.py --https-only`, or omit the flag for HTTPS+MQTTS | Disposable loopback firmware transfer with hybrid exchange but classical ECDSA authentication. HTTPS-only is intentionally PARTIAL; this comparison does not meet the strict authentication requirement. |
| Local PQC certificate experiment | OpenSSL3.5+, then `python3 certificate_test.py` | Disposable ML-DSA-65 CA/leaf, strict loopback TLS and negative controls. Does not install browser trust or test a production PKI. |
| ESP32/S3/C3 images | [Self-hosted CI build and board guide](esp32-images.md) | Baseline boots/reports; ML-DSA44 verifies fixtures and rejects malformed/wrong signatures. Neither image implements PQC HTTPS/MQTT. Build success is not a physical-board pass. |
| ESP8266 D1 mini | [Prototype and CI evidence](esp8266-d1mini.md) | Separate experimental wolfSSL hybrid-HTTPS work. Build evidence is not proof of real hardware/PQC success; do not infer simulator or firmware-distribution support. |
| ECDSA comparison only | `python3 protocol_tests.py --comparison-ecdsa` | Seventeen public-CA HTTPS/WSS controls. Classical ECDSA authentication means this is NOT strict-profile acceptance and never an automatic fallback. |

## Mac / PQC SSH and file-copy tools

Open the [SSH lab page](https://dynamicdevices.github.io/pqc-testing/ssh/) and
download the v9 public source pack. With Homebrew and Apple's Command Line Tools
already installed, run `sh mac-client.sh` in the unpacked folder. It builds
`ssh`, `ssh-keygen` and `scp`, checks the SSH algorithms, then stops. It creates
no login key and makes no connection. It does not replace Apple's SSH.

The [complete guide](../examples/oqs-ssh/README.md) keeps personal key generation,
operator enrollment, independently verified host trust, SSH login and scp copy
commands separate. The public pack contains no host keys or trust entries.
The separate profile/Terminal activation enables normal `ssh pqc-lab` and
`scp file.txt pqc-lab:./` commands without extra flags. Keep the profile outside
your normal SSH config; `. ./use-pqc.sh` selects it and the matching tools in
this Terminal. Stock scp is not the lab test. Both ML-KEM/X25519 exchange and ML-DSA-65
server/user authentication are required.

Twelve earlier Intel Mac/live-lab SSH controls passed, including classical
rejections and a real interactive shell. V8 syntax and mocked installation pass;
native scp compilation, server-side SFTP/file transfer and revised Homebrew
orchestration remain unverified. These results do not inventory SSH or extend
the Docker SBOM/CBOM to the live host. See the guide for exact boundaries.

Maintainers regenerate the key-free public ZIP and SHA256 with
`python3 examples/oqs-ssh/package.py`; the offline tests reject stale archives.

## Browser and WebAssembly simulations

Our Linux `native_sim` executable cannot simply run unchanged as a browser
WebAssembly module: its TLS backend uses host OpenSSL. Actual browser firmware
emulation does exist: [vemu](https://swedishembedded.com/en/technology/vemu)
demonstrates Zephyr firmware in WebAssembly and is commercially licensed;
[Wokwi](https://docs.wokwi.com/guides/esp32) supports browser ESP32 simulation.
Neither is integrated/proven with this project's exact firmware/PQC stack.
An ESP8266 visual sketch simulator is not proof of executing our actual firmware.
No emulator button is presented as working in this release.

See [browser verification](browser-compatibility.md), [API deployment/limits](live-suite.md)
and [dated testing evidence](testing-results.md). Assisted-by: Briar.
