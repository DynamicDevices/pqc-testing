# Test a running strict-PQC lab

`server_test.py` prints a table of 16 tests, their observations and what each
result means. Only run it against a lab you are authorised to test. It publishes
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
  --https-port 8090 --mqtt-port 8890 \
  --cafile /path/outside/repository/lab-ca.pem \
  --username pqc-test \
  --password-file /path/outside/repository/mqtt-password.txt
```

For the Dynamic Devices running lab, replace `mqtt.example.test` with
`mqtt.dynamicdevices.co.uk`. Both ports have been exercised with this strict
profile. The private laboratory CA is not in normal browser trust stores.
The initial leaf certificate expires **2 January 2027 at 14:39:22 UTC**;
the live HTTPS test reports the current leaf expiry and SHA256 prefix.

Keep the password file private (for example mode0600), outside the repository.
Alternatively provide `PQC_MQTT_PASSWORD` through your normal secret environment
mechanism; do not put its value in shell command history. A command-line
`--password` argument is deliberately not supported. The account must have
read/write access to `lab/#`, but no access to `forbidden/#`.

Use `--openssl /path/to/openssl` for a specific executable. Add `--json` for
structured results and environment versions, without credentials.
Exit codes: **0** all pass; **1** a behaviour failed; **2** setup, transport or
client errors (including runs which also have failures).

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

This fixed lab profile expects a `PQC lab: TLS 1.3` marker in the root HTTPS page
and MQTT5 ACL reason codes. It does not prove every classical algorithm is
rejected, certificate revocation, mutual TLS, embedded TLS support, physical MCU
performance or PQC compliance. The hybrid combines X25519 with ML-KEM-768;
it is not pure ML-KEM. Negotiated handshake signatures are checked; the runner
does not audit every certificate-chain signature or CA lifecycle.

Assisted-by: Briar
