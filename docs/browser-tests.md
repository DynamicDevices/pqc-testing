# Legacy ECDSA comparison tests — not strict-PQC acceptance

**Required-profile warning:** the public ECDSA profile described below does not
meet the strict ML-DSA authentication requirement. It is not a fallback or browser
compatibility proof. See the [strict browser compatibility list](browser-compatibility.md)
for the current dated status and the tests required before calling a browser compatible.

The static hub lives in `site/`. GitHub Pages serves those files, but all live
tests connect directly to the lab server. HTTPS8091 permits the exact Pages
origin `https://dynamicdevices.github.io` for its public JSON test. WSS8892 is
a native listener in a separate Mosquitto process, not a proxy or bridge to8890.
The brokers do not share MQTT state. GitHub controls TLS for the Pages hosting
connection: this project does **not** claim to enforce PQC on that connection.
It enforces hybrid exchange on the separate live test endpoints.

Click **Run HTTPS test** or **Run WebSocket test**. The public demo values are
prefilled. Tests run only on request, with a ten-second deadline. There are no
third-party scripts, telemetry, browser storage or background polling.

## Two different TLS profiles

| Profile | Ports | Key exchange | Server authentication |
| --- | --- | --- | --- |
| Strict lab | HTTPS8090 / MQTTS8890 / WSS8891 | TLS1.3, X25519MLKEM768 mandatory | ML-DSA-65 private lab CA |
| Browser lab | HTTPS8091 / WSS8892 | TLS1.3, X25519MLKEM768 mandatory | Classical ECDSA, public CA |

Certbot/Let's Encrypt currently issue conventional RSA/ECDSA certificates, not
ML-DSA. A public-CA certificate fixes normal browser trust; it does not provide
post-quantum authentication. Certificate renewal is operated separately from
this static site. Never bypass a certificate warning, import a test CA just to
make this browser profile pass, or silently permit classical-only exchange.

The legacy browser uses MQTT3.1.1/QoS0. `python3 protocol_tests.py --comparison-ecdsa` uses MQTT5/QoS1 and
prints independently observed TLS negotiation, verified certificate information,
exact message delivery and meaningful negative controls. Generic network errors
are ERROR, not proof of algorithm rejection. Exit codes:0 allPASS,1 FAIL,2 ERROR.
`server_test.py` retains the separate25strict checks and private operator login.

## Public access is not private messaging

For this ECDSA comparison profile, `pqc-demo` / `public-pqc-demo` is deliberately
public and its test traffic uses8892 under
`lab/browser/pqc-demo/#`. Anyone can subscribe, publish or interfere within that
subtree. Random per-run topics prevent accidental collisions, not malicious
injection. No production, personal or secret payloads belong here. TLS encrypts
the connection; the shared password provides no trusted individual identity.
The broker also limits connections, packet/message sizes, queues and QoS and
disables retained publications. These limits do not eliminate denial-of-service.

This describes the comparison listener's disposable test subtree. The separate
[CheerLightsQ guide](cheerlights.md) documents the public colour topic on the
strict lab listeners. Neither public demo role grants the private test suite's
full topic permissions or individual SSH access.

For your own lab, create a **new disposable identity**, never reuse an admin or
private credential. An equivalent Mosquitto ACL block is:

```text
user pqc-demo
topic readwrite lab/browser/pqc-demo/#
```

Keep anonymous access disabled and add no wider `topic` or `pattern` grants for
this identity. Add the demo password using Mosquitto's interactive password-file
tool, retaining existing accounts and owner/mode restrictions. Do not copy the
public demo password onto any private or production account. Validate positive
delivery and rejection of other namespaces; revoke by removing only this account
and ACL and reloading/restarting the browser broker. Removing it revokes access,
but cannot remove the password from Git history or other people's copies.

## Hosting and reproduction

Serve `site/` as static files, or enable this repository's GitHub Pages using
**GitHub Actions** as the source. `.github/workflows/pages.yml` starts with
`site/` from protected main on the registered Dynamic Devices org runner.
The existing publisher adds verified firmware packages, inventories and pinned
browser runtime assets to `build-site`, then uses GitHub's native Pages
deployment. Public source downloads are intentional; private logs, CA private
keys and unrelated host files must not be included.
Public fork code is never executed on the persistent runner.

The supplied page targets the DD public lab. For a different lab, update the
host, ports, public demo identity/topic and CORS origin together and test with
normal browser trust. Serving locally does not grant CORS permission to the
public DD endpoint. No adapter should be introduced to work around that check.

Assisted-by: Briar
