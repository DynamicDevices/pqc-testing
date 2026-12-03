# Native PQC MQTT over WebSockets

The DD lab exposes `wss://mqtt.dynamicdevices.co.uk:8891/mqtt` alongside
MQTTS8890 and HTTPS8090. Mosquitto terminates WSS directly using libwebsockets
and OpenSSL. There is no plaintext WebSocket listener, TLS proxy or Python
HTTP-to-MQTT adapter. This is a feasibility lab, not a compliance certificate.

## Reproduce the listener

The tested server uses Debian13 Mosquitto2.0.21, libwebsockets4.3.5 and
OpenSSL3.5.9. Confirm the actual broker and libwebsockets link to OpenSSL3.5+;
upgrading only the CLI does not upgrade the server's TLS implementation.

Keep the existing raw MQTT listener and add a second listener in the broker's
configuration. Example paths below must refer to your own securely generated
ML-DSA-65 leaf/key and trusted lab CA. Do not copy private keys into this repo.

```conf
# Global authentication: default per_listener_settings=false.
allow_anonymous false
password_file /etc/mosquitto/passwd
acl_file /etc/mosquitto/acl
max_packet_size 65536
message_size_limit 4096
max_queued_messages 100
max_inflight_messages 20
max_qos 1
retain_available false

listener 8891 0.0.0.0
protocol websockets
socket_domain ipv4
cafile /etc/mosquitto/certs/ca.pem
certfile /etc/mosquitto/certs/server-chain.pem
keyfile /etc/mosquitto/certs/server-key.pem
tls_version tlsv1.3
require_certificate false
max_connections 10
```

Use a private password file and an ACL such as `user pqc-test` followed by
`topic readwrite lab/#`. The test account must not publish to `forbidden/#`.
Neither a WebSocket Origin header nor the Upgrade is authentication.

Set `OPENSSL_CONF=/etc/pqc-lab/openssl.cnf` for the broker service, preserving
its sandbox. The tested OpenSSL configuration is:

```ini
openssl_conf = pqc_init
[pqc_init]
ssl_conf = pqc_ssl
[pqc_ssl]
system_default = pqc_defaults
[pqc_defaults]
MinProtocol = TLSv1.3
MaxProtocol = TLSv1.3
Groups = X25519MLKEM768
SignatureAlgorithms = mldsa65
```

`tls_version tlsv1.3` alone does not enforce the key exchange or signature
profile. Prove the inherited policy on your actual binary before exposing it.
Keep an exact configuration backup; a listener change needs a broker restart
and briefly interrupts MQTT. Preserve the existing IPv4-only sandbox: the
tested listener works without adding AF_INET6 or other capabilities.

Our libwebsockets build did not honour the requested loopback-only bind in the
trial. Check the real socket; do not assume configuration text provides
isolation. We tested on the final port behind unchanged default-deny ingress,
then allowed only TCP8891 after the private tests passed. Firewall startup must
install containment before starting the guest, and check actual listeners
before installing public routes. Leave other guests and global rules alone.

## Acceptance

Run the command in [server-tests.md](server-tests.md) with `--wss-port 8891`.
It uses Python's verified TLS plus a bounded standard-library RFC6455 client.
Each application connection observes the ServerHello hybrid group independently
of the explicit OpenSSL negotiation probes. The public run on 3 December 2026
passed all25checks, including the original HTTPS/raw MQTT checks.

WSS checks prove TLS1.3, X25519MLKEM768, ML-DSA-65 authentication, CA/name
verification, valid Upgrade/`mqtt` subprotocol and MQTT5 QoS1 exact delivery.
Separate negatives reject X25519-only key exchange, RSA-only authentication,
TLS1.2, wrong DNS name, an untrusted CA, bad credentials and forbidden topics.
This is not an exhaustive check of every classical algorithm or CA lifecycle.

The three ports use the same ML-DSA-65 leaf, whose SAN is
`mqtt.dynamicdevices.co.uk`; ports do not require distinct certificates.
Initial leaf SHA256:
`91e46ac6a90bd5886b529a1ccd58fe189861673e554b6dae5f50b5210129afc7`.
It expires on2January2027 at14:39:22UTC. The live report shows the current
verified certificate, protocol and fingerprint rather than assuming this snapshot.

## Browser boundary

Native browser WebSocket APIs can connect directly with
`new WebSocket("wss://mqtt.dynamicdevices.co.uk:8891/mqtt", "mqtt")`.
The browser must support this full TLS profile and trust the lab CA. Supporting
hybrid X25519MLKEM768 alone is not enough if ML-DSA certificate authentication
is unavailable. Do not enable classical fallback to make a browser work.

Browser JavaScript cannot select or inspect TLS groups/signature algorithms,
and WebSocket errors do not distinguish trust, algorithm and network failures.
A successful MQTT message proves application delivery, not independent browser
TLS-profile inspection. The CLI acceptance above is not a browser test.
Browser delivery remains a separate acceptance step before Cheerlights work.
Never ship, log or persist MQTT passwords in static pages.

Assisted-by: Briar
