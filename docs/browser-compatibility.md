# Browser compatibility: the strict PQC profile

Research checked: **4 December 2026**. **No browser/version has yet been
verified by this project against the complete strict profile.** This is a
verification list, not a claim that every browser below is incapable of it.

For this project, compatible means a browser successfully uses **both**:

- TLS1.3 with **X25519MLKEM768** hybrid key exchange; and
- **ML-DSA-65 server authentication and certificate-chain validation**.

The strict endpoints are HTTPS8090 and MQTT over WSS8891. A browser must verify
the intended lab CA and hostname without clicking through an error or disabling
verification. A normal browser cannot open raw MQTTS8890; use the protocol CLI
for that transport. A WebSocket connection must deliver a real MQTT message,
not just complete an HTTP upgrade.

## Compatibility list

| Browser | Strict-profile status | Version/platform verified here | What we know / what remains |
| --- | --- | --- | --- |
| Firefox stable / ESR | **Not yet verified** | None | Mozilla tracks ML-DSA work in NSS and Firefox. We still need a successful strict HTTPS and WSS application test in an exact released build. |
| Firefox Nightly / custom NSS build | **Candidate; not yet verified** | None | A useful investigation candidate, not an approved configuration or a proven pass. Record build, NSS version and any settings before testing. |
| Chrome / Chromium | **Not yet verified** | None | BoringSSL has ML-DSA certificate-validation work. Library support is not proof of browser TLS negotiation, trust or complete application delivery. |
| Microsoft Edge | **Not yet verified** | None | Do not infer support from Chromium or Windows cryptographic APIs. Test the actual Edge build and platform. |
| Safari | **Not yet verified** | None | No complete strict-profile pass recorded here. Record both Safari and OS versions. |
| Brave / Opera / other Chromium derivatives | **Not yet verified** | None | Sharing an engine is not an end-to-end compatibility result. Verify each product/build separately. |

Keep desktop, mobile, stable, ESR, beta and nightly results separate. Browser
names or user-agent strings alone cannot establish cryptographic capabilities.
Do not invent a minimum compatible version from a source commit or issue tracker.

## What does NOT count as compatible?

HTTPS8091 and WSS8892 use **classical ECDSA authentication**. Successful tests
against those listeners prove neither ML-DSA support nor compatibility with our
required profile. They must not be used as fallback to make this list green.
Likewise, GitHub Pages hosting TLS is a separate connection.

WebAssembly does not by itself change the browser's TLS stack. If a browser
emulator contains its own TLS implementation, record that as a separate client
with its own trust and transport evidence, not as native browser support.

## Certificate trust first

The hobbyist page also offers a [manual certificate-exception quick test](https://dynamicdevices.github.io/pqc-testing/cheerlights/connect.html#quick-browser-test)
after independently confirming the exact server certificate. That is a
separate user-chosen test mode, not the normal CA-validated compatibility
procedure below. Keep its result labelled accordingly; exceptions may be
remembered differently by each browser/profile. No agent accepts warnings or
changes trust stores automatically. Trusted-CA installation remains documented.

On 4 December 2026, direct navigation to strict HTTPS8090 in the connected
Chromium-based test browser returned **`net::ERR_CERT_AUTHORITY_INVALID`**.
That identifies an untrusted certificate authority in this test, not a proven
ML-DSA algorithm failure. Alex also reported Chrome and Brave connection failures;
their exact error codes and builds have not been independently recorded.
Later, a Network.webSocketFrameError observation in the connected test browser
identified the same `ERR_CERT_AUTHORITY_INVALID` error for WSS8891 itself.
Public8090/8891 TCP connections from the workstation succeeded. Loading the
HTTPS lab page alone, particularly after a warning exception, does not prove
that the separate WebSocket connection is trusted or that MQTT delivery works.
Alex subsequently reported that retrying the colour page after accepting the
warning appeared to work. A remembered browser/profile certificate exception
can explain this; its exact scope/lifetime has not been measured. This report
is useful application evidence, but is not a recorded browser-version pass with
normal CA/hostname validation or independent TLS negotiation evidence.

The strict server uses a private ML-DSA lab CA, not a root distributed with
browsers. Obtain the public CA and independently verify its fingerprint with
the operator. In an explicitly authorised, isolated test profile/environment,
use the browser/OS certificate manager to trust that specific CA for websites.
Chrome and Brave's certificate-manager controls vary by OS/version. Do not
import a private key, disable certificate verification, bypass an interstitial
or run with an ignore-certificate-errors flag. This work has not changed any
browser or operating-system trust store.

After explicit CA setup, test strict HTTPS8090 again, then WSS8891. A remaining
failure needs its own error evidence; CA import does not add algorithm support
or establish complete browser compatibility. Normal page JavaScript cannot
disable TLS certificate checks for fetch or WebSocket connections. A public-CA
ECDSA certificate would be a different authentication profile, not a strict-PQC
fix; no such fallback has been added.

## How to verify a browser

1. Record browser name, exact version/build, operating system, TLS-library
   version where available, and any non-default settings.
2. Obtain the public lab CA through an independently verified operator channel.
   Use an explicitly authorised isolated test profile/environment if private
   CA setup is necessary. Do not disable certificate checks or trust an
   unverified download. CA import alone does not add algorithm support.
3. Open the strict HTTPS endpoint and confirm the expected lab content. For
   JavaScript fetch tests, verify the strict endpoint's actual CORS configuration
   too: CORS failure is not proof that the cryptography is unsupported.
4. Test native WSS8891 with real MQTT authentication, subscribe, publish and
   exact returned payload. The intentionally public `pqc-demo` account now works
   on the strict broker for `cheerlights` and `lab/browser/pqc-demo/#`; see the
   [shared-channel guide](cheerlights.md). The core isolated test also supports
   operator-issued private credentials. Never publish or embed private broker
   credentials in static assets; the deliberate public demo login is separate.
5. Capture trusted server-side or TLS-client evidence for **this connection**:
   negotiated TLS version/group, ML-DSA handshake signature, certificate
   algorithms, successful name/chain verification and application result.
   Browser JavaScript cannot independently inspect all those values.
6. Confirm that wrong-hostname/untrusted-chain conditions fail and that the
   strict listener still rejects classical-only clients. Use controlled clients
   for TLS capability negatives that the browser cannot select itself.
7. Record PASS, FAIL, BLOCKED or NOT TESTED with date and evidence. A generic
   browser/network error is inconclusive; distinguish missing CA trust,
   algorithm incompatibility, DNS/network, credentials and CORS.

The server-side25-check strict API, Python CLI and host-OpenSSL Zephyr
simulator are **not browser compatibility tests**. Their passes cannot populate
the browser's verified-version column.

## Primary sources and their limits

- [Mozilla NSS ML-DSA support, bug1983320](https://bugzilla.mozilla.org/show_bug.cgi?id=1983320):
  implementation work including TLS; not our end-to-end browser result.
- [Firefox ML-DSA certificate support, bug2092696](https://bugzilla.mozilla.org/show_bug.cgi?id=2092696):
  Firefox-facing work; certificate viewing/parsing alone does not prove a handshake.
- [BoringSSL ML-DSA certificate-validation change](https://chromium.googlesource.com/external/gob/boringssl/boringssl/+/f59cecb93538665599138c29c480b97b44ceb51d):
  library validation support, not a browser compatibility certification.
- [Chrome's quantum-resistant HTTPS programme](https://security.googleblog.com/2026/02/):
  describes the public-web certificate migration, distinct from our private
  ML-DSA-65 X.509 lab profile.

Update this list only with a dated vendor source or a reproducible exact-build
test. Preserve the distinction between researched capability and observed support.

Assisted-by: Briar.
