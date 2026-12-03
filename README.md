# PQC testing

Post-quantum cryptography feasibility tests for Zephyr, firmware signatures,
MQTT over TLS (MQTTS), and HTTPS, by Dynamic Devices.

This is an experimental test project, not a production-ready security stack
or a claim of PQC compliance. The public source package is being prepared;
this initial candidate contains the project metadata and licence, not yet the
portable test harnesses or a deployable server.

## What has been tested

The following results come from the original local experiments. They have not
yet been reproduced from this public candidate.

| Area | Observed result | Remaining work |
| --- | --- | --- |
| Firmware signatures | ML-DSA-44 cross-build for nRF52840; bidirectional signature interoperability with OpenSSL; ARM emulation accepts valid firmware and rejects eight invalid cases | Physical-device measurements and boot/update integration |
| HTTPS | Host loopback TLS 1.3 with X25519MLKEM768; certificate validation and corrupted-download rejection | Zephyr networking client and deployed server |
| Certificates | Host TLS with ML-DSA-65 CA and server certificates; strict hybrid key exchange; classical-only key exchange and signature capabilities rejected | Embedded TLS compatibility and deployment |
| MQTTS | Test harness prepared, but local broker startup was blocked by host confinement | Successful broker/client tests, including classical-only rejection |

Hybrid key exchange is not the same as a post-quantum certificate signature.
The initial HTTPS tests used classical ECDSA certificates. The separate
certificate experiment used ML-DSA-65 signatures. Neither result proves that
Zephyr's TLS stack supports those combinations.

## Planned test server

A separate lightweight container will host a Mosquitto broker and an HTTPS
server. Proposed public ports are **8890 for MQTTS** and **8090 for HTTPS**.
Neither endpoint is deployed by this candidate.

The strict test profile is TLS 1.3, X25519MLKEM768 key exchange and ML-DSA-65
server authentication, without classical-only fallback. A passing test must
observe the negotiated group and signature, perform a real MQTT exchange or
HTTPS transfer, and prove that classical-only clients fail.

Use a private laboratory CA and hostname-specific server certificate, with SAN,
serverAuth EKU, digitalSignature key usage and CA:false for the leaf. The public
examples will use `mqtt.example.test`. Keep all private keys and credentials
outside the repository. Lab certificates are not publicly trusted browser
certificates or a production PKI recommendation.

## Reproducibility work still needed

Port and publish the existing harnesses with configurable workspace, SDK and
hostname settings; pin dependencies; add setup instructions and CI; and retain
the negative tests. Do not copy private infrastructure records or raw local
logs into the public package.

The local experiments used OpenSSL 3.5.5, Zephyr 4.4.2 at commit
`dccb09599635bdff17633fa7e9dab014b91dce90`, and the Dilithium reference
implementation at commit `d35ba3fe5449bee3e6d43e1f296c3ca818bd36be`.
These are experiment identities, not a blanket recommendation to deploy those
versions without checking current support and advisories.

## Licence

Our original code and documentation are licensed under the [MIT licence](LICENSE).
Third-party components retain their own licences; see [THIRD_PARTY.md](THIRD_PARTY.md).

Assisted-by: Briar
