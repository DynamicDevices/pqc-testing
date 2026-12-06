# S2 Mini CheerLightsQ with the HW-705 shield

This separate **ESP-IDF** target is for an ESP32-S2 Mini with **4 MB flash**
and one WS2812B HW-705 shield. It is not the Zephyr baseline/verifier image or
an ESP32-WROOM build. Keep the assembly disconnected from KC heater, relay and
mains circuitry. PSRAM stays disabled. Firmware credentials are not embedded.

## Shield connection

The single-LED shield normally takes data from **D2** on its D1 Mini header.
That position is **GPIO33 on the S2 Mini**, not ESP8266 GPIO4. Compare the
[single-LED shield documentation](https://tasmota.github.io/docs/WS2812B-RGB-Shield/)
and [official S2 pinout](https://www.wemos.cc/en/latest/_static/boards/s2_mini_v1.0.0_4_16x9.jpg).
An HW-705-specific manufacturer schematic has not been verified. This is the
expected clone mapping, not a continuity measurement or passed LED test.

The driver sends one GRB pixel through RMT, at 800 kbit/s with an 80 us low
latch. Channel values are limited to **16/255**, about 6% maximum brightness.
The LED is initially off; accepted documented CheerLights colours change it.
Check header orientation, 5 V and common ground with USB power disconnected
before changing the shield. Do not select the seven-LED shield's D4 mapping.

## Flash and set up Wi-Fi

Open the [programming matrix](https://dynamicdevices.github.io/pqc-testing/#firmware-title)
in desktop Chrome or Edge. Select **S2 Mini · CheerLightsQ · HW-705**.
The row is enabled only after a trusted successful main build and checked
publication; pending/failed/newer source has no older-image fallback.
Review its exact source, compiled config, manifest, build run and evidence links.

The factory layout has bootloader at **0x1000**, partition table at **0x8000**
and application at **0x10000**. Wrong chips, provisioned security settings and
insufficient flash are refused. There is no full-chip erase or fuse operation.
Use BOOT plus RESET if the ROM downloader is needed.

After programming, reopen the native USB serial console at **115200**. Its USB
identity may change. The existing Wi-Fi setup form sends SSID, WPA2 password
and initial UTC time directly from the browser to the board. Do not send Wi-Fi
credentials through chat. They are held in **RAM only**, never NVS or GitHub;
reset/power loss requires setup again. USB console input is not echoed.
The S2 repeats the non-secret setup-ready banner while waiting with no input,
so attaching the browser after boot does not lose the setup opportunity.

Expected stages are `CQ_LED_READY gpio=33 count=1 order=GRB brightness=16`,
`CQ_SETUP_READY`, `CQ_CONFIG_ACCEPTED`, `CQ_WIFI_CONNECTED`, `CQ_TLS_VERIFIED`,
`CQ_SUBSCRIBED`, then `COLOUR received=... topic=cheerlights`.
Confirm the physical LED matches received colours. A subscription alone is
not a passed colour test. Record failures and memory diagnostics without
including credentials. No browser colour transmission or broker administration
is added; this client follows accepted colours on the existing topic.

## Limits

The existing strict TLS1.3, X25519MLKEM768, ML-DSA-65, CA/hostname validation,
public restricted demo broker identity and topic validation remain unchanged.
No classical fallback, persistent credentials or additional broker permissions
are introduced. Browser-supplied UTC is part of the existing trust boundary.

Build success does not prove the S2's Wi-Fi, native USB setup, physical LED,
PQC TLS interoperability, peak runtime RAM/stack or PSRAM operation. Those need
exact-image hardware observations. No production, verified-boot, OTA or
certification acceptance is claimed. See the [client overview](../firmware/cheerlightsq/README.md).

Assisted-by: Briar
