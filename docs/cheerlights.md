# CheerLights meets Post-Quantum Crypto

Pick a colour on the [CheerLights Lab](https://dynamicdevices.github.io/pqc-testing/cheerlights/)
and everyone connected to **our shared PQC channel** can receive it. This is
inspired by Andy Stanford-Clark's Christmas-tree controller. It is not a bridge
to worldwide CheerLights and doesn't change Andy's tree unless he connects it.

## Try it on the page

1. Click **Join the colour channel**. No signup: the intentionally public demo
   login is used automatically.
2. Select a colour and click **Share this colour**.
3. Open another copy of the page and join there too. Send from either page:
   both previews should change when the broker delivers the message.

The preview changes only on receiving a recognised colour from the broker,
not just because a button was clicked. Other people's changes arrive while
connected. Visits end after five minutes; click Join again to reconnect.
Join before sending: there is no retained last colour or offline history.

For quick hobbyist browser testing, the page now leads with a human-chosen
certificate exception after independently checking the exact lab server
certificate fingerprint. See [quick test steps](https://dynamicdevices.github.io/pqc-testing/cheerlights/connect.html#quick-browser-test).
Some browsers remember an exception and let a later colour connection work;
its scope/lifetime vary. This is not normal CA-validated browser compatibility.
The [trusted-authority installation guide](https://dynamicdevices.github.io/pqc-testing/cheerlights/connect.html#trust-the-ca)
remains the more repeatable alternative. CLI/device clients still verify their
hostname and explicit CA; their checks have not been disabled.

**Browser support is still experimental:** no browser/version has been verified
for our complete strict profile. A failed connection may be a browser, trust,
network or server issue; it is not a passing security test. We never fall back
to classical authentication. See [browser compatibility](browser-compatibility.md).

## Bring a subscriber

The [step-by-step connection page](https://dynamicdevices.github.io/pqc-testing/cheerlights/connect.html)
has the public lab CA download/fingerprint, all connection settings, a
two-listener experiment and device callback pseudocode. Its browser help links
to the strict HTTPS check so visitors can see the browser's actual TLS error.
The CA is a deliberately public trust anchor, not a private key. Check its
certificate fingerprint with the operator before trusting it; use `--cafile`
for CLI clients rather than changing the whole operating system's trust store.

For a persistent custom implementation, use a unique MQTT client ID and clean
session, subscribe again after reconnect, keep the library's network/keepalive
loop running and retry with backoff rather than hammering the small lab broker.
Accept only the listed UTF-8 colour names (at most 16 bytes), ignoring invalid
UTF-8 and other payloads without changing LEDs. This topic has no retained state.

| Setting | Value |
| --- | --- |
| Broker | `mqtt.dynamicdevices.co.uk` |
| Secure MQTT port | `8890` |
| Secure browser WebSocket URL | `wss://mqtt.dynamicdevices.co.uk:8891/mqtt` (subprotocol `mqtt`) |
| Username | `pqc-demo` |
| Deliberately public password | `public-pqc-demo` |
| Shared topic | `cheerlights` (exact, lowercase) |
| Payload | One lowercase colour name as UTF-8, not JSON |
| Colours | `red`, `green`, `blue`, `cyan`, `white`, `oldlace`, `magenta`, `yellow`, `orange`, `pink`, `purple` |
| Page delivery | MQTT 3.1.1, QoS 0, non-retained |
| Required TLS | TLS 1.3, X25519MLKEM768 hybrid key exchange, ML-DSA-65 server/chain authentication |

Use a Mosquitto client linked against OpenSSL 3.5+ with ML-DSA support, and
obtain the **public lab CA** from the operator through an independently verified
channel. Do not copy private keys or bypass certificate verification.
The public certificate is also served from
`https://dynamicdevices.github.io/pqc-testing/cheerlights/lab-ca.pem` over
GitHub Pages' normal hosting TLS; confirm its fingerprint independently before
using it as a trust anchor.

Certbot's standard [supported key types](https://eff-certbot.readthedocs.io/en/stable/using.html#rsa-and-ecdsa-keys)
are RSA/ECDSA, not this ML-DSA-65 profile. Certbot is an ACME client, not a CA
that signs certificates. A normal public-CA certificate would be a different
authentication profile, not a strict-PQC fix; no substitution is performed.

Start two copies of this subscriber, then publish from a third terminal:

```sh
mosquitto_sub -h mqtt.dynamicdevices.co.uk -p 8890 \
  --cafile /absolute/path/lab-ca.pem --tls-version tlsv1.3 \
  -u pqc-demo -P public-pqc-demo -t cheerlights -q 0 -C 1 -W 60
```

```sh
mosquitto_pub -h mqtt.dynamicdevices.co.uk -p 8890 \
  --cafile /absolute/path/lab-ca.pem --tls-version tlsv1.3 \
  -u pqc-demo -P public-pqc-demo -t cheerlights -q 0 -m purple
```

Both subscribers should print `purple`. This proves fan-out through the strict
broker, not that any physical LED changed. Adapt your device code to subscribe
to this broker/topic, validate the colour against the list, then update the LEDs.
The recorded successful fan-out used verified Python clients on server loopback.
A separate native Mosquitto CLI trial toward the public hostname did not complete
before its executor deadline; the commands above are setup examples, not a
claimed end-to-end pass for that trial or a visitor's network.
Existing CheerLights devices need compatible PQC software; changing their broker
address alone doesn't add PQC support.

Anyone knows this password and can inject messages or consume lab capacity.
Never send secrets or use production credentials. Validate every received
payload; don't render arbitrary HTML or execute messages. The broker grants this
public user only `cheerlights` and `lab/browser/pqc-demo/#`, not arbitrary topics.
We keep existing broker connection/message limits; public access is not a
guarantee against abuse or a trustworthy identity for a sender.

## What shows the crypto is working?

The browser cannot report the negotiated TLS algorithms to JavaScript. The
[protocol suite](test-guide.md) separately checks real strict handshakes,
certificate verification and classical-client rejection. The shared colour
check adds two independent subscribers, while invalid login and forbidden-topic
checks confirm that public access hasn't removed authentication or topic limits.
See the README for dated results; simulated JavaScript tests aren't live
browser/PQC evidence. GitHub Pages' own hosting TLS is a separate connection.

## Replicate the broker permission

For operators of a copy of this lab, keep the strict TLS configuration from
the server setup guide. Save private before-images of the broker's existing
password/ACL files first. Enroll the deliberately public identity using
`mosquitto_passwd -b /path/to/lab/passwd pqc-demo public-pqc-demo` and add only:

```text
user pqc-demo
topic readwrite lab/browser/pqc-demo/#
topic readwrite cheerlights
```

Preserve other users and their permissions. Keep anonymous access disabled,
`retain_available false`, and existing message/connection/resource limits.
Apply through the broker's supported reload/restart mechanism, then check
service health, two-subscriber delivery, bad-password and forbidden-topic
rejection and the strict TLS controls before making the page public. Restore
only your changed files if a check fails; don't relax TLS or sandbox controls.
The deployed lab needed a service restart because its confined reload command
couldn't signal the privilege-dropped daemon; no capabilities were added.

## Credits

Andy Stanford-Clark and Arlen Nipper co-invented MQTT. Andy's controller inspired
this experiment; Hans Scharler created CheerLights. The supplied portrait has a
tiny connected-mousetrap Easter egg and retains the reference photo's model
triceratops. See [artwork attribution and CC BY-SA licence](../THIRD_PARTY.md#cheerlights-artwork).
Code is MIT; this is not an endorsement by Andy or the original photographer.

Assisted-by: Briar
