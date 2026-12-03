# PQC testing

Post-quantum cryptography feasibility tests for Zephyr, firmware signatures,
MQTT over TLS (MQTTS), and HTTPS, by Dynamic Devices.

This is an experimental test project, not a production-ready security stack
or a claim of PQC compliance. The harnesses test signatures, host loopback TLS
and emulated verification, plus live strict-PQC HTTPS/MQTTS connections. They do
not implement Zephyr TLS.
See [reproduction instructions](docs/reproduce.md) for setup, test order and
limitations.

## Test the running HTTPS and MQTT servers

Run the explained 16-test table against an authorised lab:

```sh
python3 server_test.py --host mqtt.example.test \
  --https-port 8090 --mqtt-port 8890 \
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

## What has been tested

The following results come from the original local experiments. Ported-source
validation is recorded separately; do not assume the whole matrix has been rerun.

| Area | Observed result | Remaining work |
| --- | --- | --- |
| Firmware signatures | ML-DSA-44 cross-build for nRF52840; bidirectional signature interoperability with OpenSSL; ARM emulation accepts valid firmware and rejects eight invalid cases | Physical-device measurements and boot/update integration |
| HTTPS | Loopback and deployed TLS1.3 with X25519MLKEM768; real verified HTTPS transfer and negative controls | Zephyr networking client |
| Certificates | Host TLS with ML-DSA-65 CA and server certificates; strict hybrid key exchange; classical-only key exchange and signature capabilities rejected | Embedded TLS compatibility and deployment |
| MQTTS | Deployed Mosquitto: verified PQC TLS, authenticated MQTT5 QoS1 publish/subscribe; bad password, forbidden topic and classical-only clients rejected | Zephyr networking client |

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

## Remaining work

Complete ported-source publication, then integrate and measure a Zephyr
networking client. Do not copy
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
