# CheerLightsQ client — experimental development

The separate [S2 Mini / HW-705 build](../../docs/cheerlightsq-s2mini.md) uses
native USB setup and one low-brightness WS2812B on GPIO33. The WROOM build
below retains UART setup and serial-only colour output. Both use ESP-IDF,
not the offline Zephyr signature-test firmware. Hardware acceptance remains
separate from a successful build or public download.

ESP32-WROOM-32 client using the official Espressif `esp-pqc` component, with
TLS1.3, X25519MLKEM768, ML-DSA-65-only authentication, the lab CA and broker
hostname verification. MQTT3.1.1 uses the deliberately public restricted demo
account. Only the exact `cheerlights` topic and documented colour names are
accepted. Received colours print on UART0 at115200; no LED is needed.

Status: **source candidate, not an accepted or downloadable firmware image**.
See [the development record](../../docs/cheerlightsq-clients.md). Topic builds
retain diagnostics only. Main can export the complete experimental image after
maintained-source, [runtime/notice review](../../docs/cheerlightsq-licences.md),
configuration, layout and exact-image inventory checks. Trusted Pages publication
and freshness remain required before browser flashing is offered. Physical TLS,
colour reception and target peak RAM/stack remain pending, not inferred from a
successful build or host interoperability test.

## USB setup protocol1

The client emits `CQ_SETUP_READY protocol=1 persistence=ram baud=115200` and
waits for one UTF-8 JSON object terminated by LF. The object has exactly four
fields: `cmd` (`configure`), `ssid` (1–32 bytes), `password` (8–63 bytes, WPA2
or stronger), and `unix_time` (integer UTC seconds,2026–2099). The browser must
provide those inputs locally; never send Wi-Fi passwords through chat or CI.
The UART input is not echoed, and diagnostics never include submitted values.

Overflow, malformed/extra/duplicate fields, Unicode NUL and invalid time/lengths
are rejected. After `CQ_CONFIG_ACCEPTED`, inputs are held in runtime RAM only;
Wi-Fi storage is explicitly RAM, not NVS. A reset/power cycle requires setup
again. The supplied local time initializes certificate validity checking; the
USB setup computer is part of the trust boundary. No unauthenticated network
clock is used to override it.

`CQ_WIFI_CONNECTED`, `CQ_TLS_VERIFIED` and `CQ_SUBSCRIBED` report separate
stages. Only `COLOUR received=<name> topic=cheerlights` proves colour receipt.
Failures disconnect and retry with capped backoff. A completed flash or MQTT
subscription alone is not a successful colour test.

ESP8266 remains unsupported by this Espressif stack. There is deliberately no
ESP8266 image, classical fallback or false acceptance claim here.

Assisted-by: Briar
