# CheerLightsQ client — experimental development

ESP32-WROOM-32 client using the official Espressif `esp-pqc` component, with
TLS1.3, X25519MLKEM768, ML-DSA-65-only authentication, the lab CA and broker
hostname verification. MQTT3.1.1 uses the deliberately public restricted demo
account. Only the exact `cheerlights` topic and documented colour names are
accepted. Received colours print on UART0 at115200; no LED is needed.

Status: **source candidate, not an accepted or downloadable firmware image**.
See [the development record](../../docs/cheerlightsq-clients.md). The admitted
runner workflow builds a compile-only report, not public firmware. Security
updates to the vendor Mbed TLS fork remain a release gate. Peak RAM, physical
colour receipt, image inventories and the served installer are not yet proved.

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
