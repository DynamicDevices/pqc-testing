# Andy's CheerLightsQ webhook

Open https://stanford-clark.com/cheerlightsQ/ and choose a colour.
The existing tile UI sends this request:

```javascript
const webhookUrl = 'https://mqtt.dynamicdevices.co.uk:8090/api/cheerlights';
// POST application/json: {"colour":"purple"}
// Success response: {"success":1,"colour":"purple"}
```

There is a colon after `https`, not a semicolon. Keep the final JavaScript
semicolon outside the URL's quotes. No MQTT password belongs in this page.

## What happens

The browser sends HTTPS directly to our strict-PQC endpoint. A private,
non-root adapter publishes the allowed colour to topic `cheerlights` on our
broker using verified strict-PQC MQTTS. All currently subscribed lab devices
can receive it. This is our experimental channel, not the worldwide CheerLights
network. The adapter does not publish to the worldwide service.

Only eleven lowercase names are accepted: red, green, blue, cyan, white,
oldlace, magenta, yellow, orange, pink and purple. The destination/topic cannot
be supplied by the visitor. MQTT credentials stay on the server and its private
account can write only this exact topic. A successful response means a QoS 1
broker acknowledgement—not that a physical tree changed colour.

## If it cannot connect

The endpoint requires TLS 1.3, X25519MLKEM768 hybrid key exchange and ML-DSA-65
authentication, with no classical fallback. Browser support and certificate
trust both matter. Follow the [lab certificate guide](https://dynamicdevices.github.io/pqc-testing/cheerlights/connect.html#quick-browser-test)
and [CA installation instructions](https://dynamicdevices.github.io/pqc-testing/cheerlights/connect.html#trust-the-ca).
The page's own hosting/CDN connection is separate; its security is not proved
by the API connection.

Allowed browser origins are `https://stanford-clark.com`,
`https://www.stanford-clark.com` and `https://dynamicdevices.github.io`.
The `/cheerlightsQ/` path does not change the origin. JSON requests use an
OPTIONS preflight, then POST. Changing CORS cannot fix a TLS or certificate
failure. CORS is not authentication: non-browser clients can forge/omit Origin.
This is deliberately public lab colour control, not a private control system.

Requests are limited to 256 bytes, four concurrent adapter operations,
12 accepted changes per minute per client IP and 60 per minute globally.
If you see HTTP 429, stop sending and wait a minute; other clients behind the
same public IP share its allowance. Do not retry continuously.

## What we verified on 4 December 2026

- Eleven public API checks passed: exact-origin preflights, independent
  MQTTS delivery, rejected origins/invalid input/methods and rate limiting.
- The existing 25-test strict-PQC protocol suite remained passing.
- In Brave's existing Work profile, clicking PURPLE on Andy's actual page
  displayed `CheerLights 'purple'!`. An independent subscriber received
  `purple` on the public broker with CA/hostname verification, TLS 1.3,
  X25519MLKEM768 and AES-256-GCM.

No browser warning was bypassed and no trust settings were changed during
this check. Existing profile trust/exception state was not reset, so this is
not proof that a fresh browser profile will work without setup. No physical
LEDs were observed. See [device connection instructions](https://dynamicdevices.github.io/pqc-testing/cheerlights/connect.html)
for subscribing your own implementation; use a unique MQTT client ID.

For your own independent server, use the [Docker pack](../examples/andysc/README.md)
and substitute its hostname in the one URL line. Review the
[SBOM/CBOM guide](inventories.md); those inventories describe the Docker build,
not the hosted server just tested.

Assisted-by: Briar.
