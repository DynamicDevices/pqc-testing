# Test a running strict-PQC lab

`server_test.py` prints a table of 25 tests, their observations and what each
result means. HTTPS, MQTTS/MQTT and MQTT-over-WSS have separate sections, with a colour-coded
summary at the top. Each test has a result/name/timing row, followed by wrapped
`Observed` and `Means` lines. Expected rejections are explicitly labelled.
Output fits the terminal width (40–120 columns). Only run it against a lab you
are authorised to test. It publishes
a small message on a unique `lab/pqc-check/…` topic and attempts a forbidden
publish. Do not point it at a production broker.

## Requirements and command

Use Python3 linked against **OpenSSL3.5+**, plus an **OpenSSL3.5+ CLI**. These
can be different installations; the runner prints both versions and refuses an
older one. No pip dependencies are needed. Obtain the public lab CA PEM and
test password independently from the operator. Do not copy the CA private key
or bootstrap trust by downloading a CA through the same unverified connection.

```sh
python3 server_test.py \
  --host mqtt.example.test \
  --https-port 8090 --mqtt-port 8890 --wss-port 8891 \
  --cafile /path/outside/repository/lab-ca.pem \
  --username pqc-test \
  --password-file /path/outside/repository/mqtt-password.txt
```

For the Dynamic Devices running lab, replace `mqtt.example.test` with
`mqtt.dynamicdevices.co.uk`. All three ports have been exercised with this strict
profile. The private laboratory CA is not in normal browser trust stores.
The initial leaf certificate expires **2 January 2027 at 14:39:22 UTC**;
the live HTTPS test reports the current leaf expiry and SHA256 prefix.

Keep the password file private (for example mode0600), outside the repository.
Alternatively provide `PQC_MQTT_PASSWORD` through your normal secret environment
mechanism; do not put its value in shell command history. A command-line
`--password` argument is deliberately not supported. The account must have
read/write access to `lab/#`, but no access to `forbidden/#`.

Use `--openssl /path/to/openssl` for a specific executable. Add `--json` for
structured results, environment versions and verified endpoint/certificate
details, without credentials. Existing `environment` and `tests` fields are
retained; `endpoints` is an additional field.
Exit codes: **0** all pass; **1** a behaviour failed; **2** setup, transport or
client errors (including runs which also have failures).

## Colours, protocols and certificates

Interactive terminals use green **PASS**, red **FAIL**, amber **ERROR** and cyan
section headings. Status words remain visible without colour. Redirection,
`NO_COLOR` and `TERM=dumb` disable automatic colour. Override with
`--color always` or `--color never`; `--json` never contains colour escapes.

Each endpoint shows the observed application protocol (HTTP version/status or
MQTT5/QoS1), TLS version, cipher, hybrid key exchange and TLS handshake signature.
Certificate information comes from the actual CA/name-verified Python TLS peer:
subject, issuer, DNS SANs, public-key algorithm, certificate-signature algorithm,
validity dates, full days remaining and full leaf SHA256 fingerprint. The TLS
handshake signature and X.509 certificate signature are labelled separately.
If endpoints present the same leaf, its details are shown once and the
other endpoints reference it. Missing verified information is not filled in
from an expected/configured profile. This is leaf inspection, not a complete
certificate-chain or revocation audit.

## Reading the results

| Test | Expected observation | What it establishes |
| --- | --- | --- |
| PQC TLS, each port | TLS1.3, X25519MLKEM768, mldsa65, verified CA/name | Hybrid key establishment and PQC server authentication; neither alone is sufficient |
| Reject classical group | X25519-only client gets a fatal handshake alert | No classical-only key-exchange fallback for this client |
| Reject classical signature | RSA-only client gets a fatal handshake alert | Required PQC signature capability cannot be replaced with this classical choice |
| Reject TLS1.2 | Fatal protocol-version alert | TLS1.3 is required |
| Reject wrong name | Certificate hostname verification error | Client authenticates the requested DNS name |
| Reject untrusted CA | Certificate trust error with an empty trust store | Client does not silently trust the lab CA |
| HTTPS page | HTTP200 and expected lab marker | Actual verified data transfer, not just a handshake |
| MQTT publish/subscribe | MQTT5 QoS1 exact topic/payload delivery | Valid credentials, subscription and publication work over verified hybrid TLS |
| MQTT bad password | CONNACK0x86/0x87 | Invalid credentials are refused |
| MQTT forbidden topic | PUBACK0x87 | Publication is restricted by the test-account ACL |
| WSS MQTT publish/subscribe | HTTP101, `mqtt` subprotocol, MQTT5 QoS1 exact delivery | Native MQTT over WebSockets works over CA/name-verified hybrid TLS |
| WSS bad password / forbidden topic | CONNACK0x87 / PUBACK0x87 | WebSocket Upgrade does not bypass MQTT authentication or ACLs |

**PASS on a negative test means rejection happened for the expected reason.**
A timeout, refused TCP connection, unsupported local algorithm or setup error
is **ERROR**, never proof of PQC enforcement. **FAIL** means the expected
behaviour/evidence was absent. Resolve errors and failures before concluding
that the lab passes. Tests continue so the table shows the other results too.

OpenSSL checks explicitly select capabilities and verify the negotiated group
and signature. Python application connections independently validate CA/name and
observe the actual ServerHello group ID **0x11ec** (X25519MLKEM768). They use
maintained OpenSSL group defaults: Python's `set_ecdh_curve()` API does not
accept this hybrid group name. The strict server must reject other groups.
An HTTP group header is not used as cryptographic proof.

The six TLS checks run separately against every port. WSS adds three MQTT
checks, bringing the original 16 checks to 25. The WSS transport validates the
RFC6455 Upgrade/accept proof and MQTT subprotocol, masks client frames, and
bounds headers, messages, fragments and control frames. No third-party Python
WebSocket package is needed. See [Mosquitto WSS setup](mqtt-wss.md).

This fixed lab profile expects a `PQC lab: TLS 1.3` marker in the root HTTPS page
and MQTT5 ACL reason codes. It does not prove every classical algorithm is
rejected, certificate revocation, mutual TLS, embedded TLS support, physical MCU
performance or PQC compliance. The hybrid combines X25519 with ML-KEM-768;
it is not pure ML-KEM. Negotiated handshake signatures are checked; the runner
does not audit every certificate-chain signature or CA lifecycle.

Assisted-by: Briar
