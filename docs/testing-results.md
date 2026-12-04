# Latest recorded server test results

Public lab: `mqtt.dynamicdevices.co.uk`, **3 December 2026 at18:07:31GMT**.
**25 PASS · 0 FAIL · 0 ERROR**. This is a dated run, not ongoing monitoring.
Client Python TLS and OpenSSL CLI both used OpenSSL3.5.5.

[Full terminal report with observations and meanings](results/2026-12-03-server-tests.txt)
is rendered from that run's saved results, using the current report formatter.
It is not a new network run. [Reproduction command](server-tests.md).

## HTTPS — port8090

| Check | Result | Time |
| --- | --- | --- |
| PQC TLS | PASS |249ms |
| Reject classical group | PASS |111ms |
| Reject classical signature | PASS |107ms |
| Reject TLS1.2 | PASS |104ms |
| Reject wrong name | PASS |106ms |
| Reject untrusted CA | PASS |114ms |
| HTTPS page | PASS |235ms |

## MQTTS / MQTT — port8890

| Check | Result | Time |
| --- | --- | --- |
| PQC TLS | PASS |216ms |
| Reject classical group | PASS |112ms |
| Reject classical signature | PASS |129ms |
| Reject TLS1.2 | PASS |116ms |
| Reject wrong name | PASS |114ms |
| Reject untrusted CA | PASS |99ms |
| MQTT publish/subscribe | PASS |568ms |
| MQTT reject bad password | PASS |237ms |
| MQTT reject forbidden topic | PASS |350ms |

## WebSocket tests — MQTT over WSS, port8891

| Check | Result | Time |
| --- | --- | --- |
| WSS PQC TLS | PASS |318ms |
| WSS reject classical group | PASS |105ms |
| WSS reject classical signature | PASS |208ms |
| WSS reject TLS1.2 | PASS |111ms |
| WSS reject wrong name | PASS |210ms |
| WSS reject untrusted CA | PASS |195ms |
| WSS MQTT publish/subscribe | PASS |794ms |
| WSS MQTT reject bad password | PASS |437ms |
| WSS MQTT reject forbidden topic | PASS |477ms |

WSS negotiates HTTP101 with the `mqtt` subprotocol, then performs authenticated
MQTT5 QoS1 exact topic/payload delivery. TLS terminates at Mosquitto itself.
There is no HTTP-to-MQTT adapter or reverse-proxy TLS substitution.

## Protocol and certificate evidence

All three endpoints observed TLS1.3, hybrid **X25519MLKEM768**, handshake
signature **mldsa65**, and cipher **TLS_AES_256_GCM_SHA384**. Application
connections also checked the actual ServerHello group0x11ec, rather than
trusting an HTTP header or configured policy alone.

The verified shared leaf has subject/SAN `mqtt.dynamicdevices.co.uk`, issuer
`Dynamic Devices PQC Test CA`, ML-DSA-65 public key and ML-DSA-65 certificate
signature. CA and hostname verification passed. Leaf SHA256:
`91e46ac6a90bd5886b529a1ccd58fe189861673e554b6dae5f50b5210129afc7`.
Valid3December2026 14:39:22UTC through2January2027 14:39:22UTC.
The full report records29full days remaining at the time of this run.

For negative checks, PASS means the expected TLS/certificate/MQTT rejection
was observed. Timeouts and connection failures are errors, never PQC proof.
The classical controls specifically offer X25519-only key exchange or RSA-only
authentication; this is not exhaustive testing of every classical algorithm.

## Browser preflight — separate, blocked

On3December2026, Brave browser navigation to
`https://mqtt.dynamicdevices.co.uk:8891/mqtt` stopped with
`net::ERR_CERT_AUTHORITY_INVALID`. This is a TLS trust preflight on the native
WSS listener, not a successful HTTP Upgrade or browser MQTT delivery test.
No warning bypass or browser trust modification was performed.

The private lab CA is not trusted by this browser. Once trust is deliberately
configured by the operator, full ML-DSA certificate authentication and hybrid
key-exchange support still need proving. Do not infer either from this error,
or claim browser success from the Python results. Browser JavaScript cannot
independently inspect the negotiated TLS group/signature algorithms.

Assisted-by: Briar
