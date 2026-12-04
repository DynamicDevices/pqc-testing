# Validation: CheerLightsQ Docker handoff v2

4December2026. Full local Briar self-review, not independent review. This project
explicitly uses no Preloop/Sandchest; repository CI is a separate required gate.

- 25/25 strict HTTPS/MQTTS/WSS controls passed in the actual Docker image.
- 10/10 real adapter controls passed, including JSON HTTPS POST, broker PUBACK,
  independent MQTTS subscriber receipt, allowed-origin preflight, forbidden
  origins/content/fields, no browser MQTT credentials and HTTP429 rate limiting.
- 6 offline adapter regression tests passed (including all eleven colours and
  MQTT5's successful No matching subscribers PUBACK0x10).
- Official SPDX2.3 and CycloneDX1.6 JSON-schema validation passed.
- Runtime inspected: UID10001, zero effective capabilities, NoNewPrivs1,
  seccomp2, read-only root filesystem, all published ports bound127.0.0.1.
  The CA private key is absent from the running container.
- Andy's original page needs one webhook URL change, supplied as a patch. The
  pack's MIT example UI is separate; his full HTML is not redistributed. The
  browser and styling of his existing site are outside the image inventory.

## Findings fixed before acceptance

1. Mosquitto2 treats `max_qos` before any explicit listener as configuration for
   an implicit default listener. That produced1883 internally. Moved it under
   each explicit listener. Actual sockets and health gate now allow only the
   three expected wildcard ports;1883 is not present or published.
2. Negative TLS1.2 probes inherited the server-only OpenSSL signature policy,
   failing locally before ClientHello. Test clients now run with normal client
   defaults; server policy is unchanged. All negative controls require real
   server rejection, not just a nonzero client exit.
3. MQTT5 PUBACK0x10 means No matching subscribers, a successful broker acceptance.
   The adapter originally treated it as an error. It now accepts0x00/0x10 and
   rejects failure reasons; HTTP success does not claim subscriber/LED delivery.
4. Docker cp could not export tmpfs-backed files on this Engine. Export now
   streams a fixed allowlist of generated JSON artifacts, never private volumes.

## Limits

Exact image and source hashes, package versions and dated results are in
`boms/build-provenance.json` and `boms/acceptance.json`. These are local Linux
amd64 container TCP tests with genuine CA/name verification, not a browser,
internet/NAT/firewall, ARM, ESP or Zephyr qualification. Existing lab Brave tests
do not establish browser compatibility with this new independently issued CA.
No live site, Proxmox service, DNS, firewall or trust store was changed.
