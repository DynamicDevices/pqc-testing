# ESP32-S2 Mini: first Zephyr PQC test

This target is for an **ESP32-S2 Mini V1.0.0, 4 MB flash, advertised 2 MB PSRAM**,
using Zephyr's `esp32s2_lolin_mini/esp32s2` reference board. The requested XTVTX
board is a third-party variant: its wiring, flash and USB operation have not yet
been verified on hardware. Check the actual board/chip before programming it.

Use a standalone development board powered by USB, disconnected from KC heater,
relay, sensor and mains circuitry. This is not KettleCompanion application firmware.
It does not drive an application GPIO or contain Wi-Fi credentials.

## What the two images do

1. **baseline:** boot Zephyr and print a stack watermark and `RESULT: PASS`.
2. **mldsa44:** verify a synthetic ML-DSA-44 signature five times, then reject
   tampered signature/message, wrong key/context, truncated, oversized and empty
   signatures. Print verdicts, elapsed time, stack watermark and `RESULT: PASS`.

This uses the project's pinned PQ-Crystals implementation and public test fixture,
not wolfSSL or host TLS offload. It is an algorithm feasibility test, not a FIPS
validation, verified boot, OTA security, PQC HTTPS client or production image.
An image building successfully does not prove any of these tests passed on a board.

**PSRAM is deliberately disabled for this first test.** Both profiles use internal
SRAM so a clone's unknown PSRAM wiring cannot mask initial bring-up failures.
The chip has 320 KB SRAM in total; that is not available application heap.
The manifest records advertised PSRAM separately from enabled/verified memory.
Do not treat this build as evidence that the extra 2 MB works.

## Obtain the exact build

Use a successful **ESP32 test images** run with an `images-esp32s2mini` job.
Download `pqc-esp32s2mini-SOURCE_SHA` from that run, not an ESP32/S3/C3 image.
Record the run URL and full source SHA. GitHub artifacts expire after 14 days.

```sh
gh run download RUN_ID --repo DynamicDevices/pqc-testing --name pqc-esp32s2mini-SOURCE_SHA
cd baseline
sha256sum -c SHA256SUMS
```

Read `manifest.json`: it must name `esp32s2_lolin_mini/esp32s2`, `esp32s2`,
the intended profile, `flash_offset: 0x1000`, 4 MB flash, USB CDC console and
`psram_enabled: false`. `hardware_tested` and `pqc_tls` are false.
The package includes the effective `.config`, devicetree, linker map, licences,
inventories and compiler stack-usage report. Static reports are not whole-thread
worst-case bounds or runtime headroom measurements.

## Flash baseline first

Use esptool 5.2.0 in an isolated environment. Verify the chip and flash capacity
before writing. Use the actual detected port, not this placeholder:

```sh
esptool --chip esp32s2 --port /dev/ttyACM0 flash-id
esptool --chip esp32s2 --port /dev/ttyACM0 write-flash --flash-mode dio --flash-size 4MB 0x1000 zephyr.bin
```

If needed, enter the ROM downloader by holding BOOT, pressing/releasing RESET,
then releasing BOOT. Some boards require unplug/replug with BOOT held. Use a
data-capable USB cable. Never use `--force`, burn fuses, disable security or run
a whole-chip erase to work around an unidentified failure. Do not write to a
production, encrypted or secure-boot-enabled device with this unsigned image.

## Read the native USB console

These images explicitly select Zephyr's **USB CDC ACM** console because the Mini
normally connects its USB port directly to the ESP32-S2, rather than a UART bridge.
Firmware USB and ROM-download USB can enumerate as different ports. After reset,
find the new CDC port and open a serial terminal at 115200 baud with DTR asserted.
The application waits up to 30 seconds for DTR, then runs the tests once regardless.
No periodic tests, background monitoring or flash-persisted counters are added.

If the terminal misses the output, reset/reconnect and open it again promptly.
No output is an incomplete test, not a pass. If USB never enumerates, preserve
the image identity and error, recover to the ROM downloader and investigate the
clone/USB support rather than repeatedly reflashing the same failed image.

Baseline must print `RESULT: PASS`. Then verify checksums and flash the `mldsa44/`
image in the same way. All acceptance and rejection lines must say PASS, followed
by `RESULT: PASS`. Preserve any exception, watchdog reset or stack-sentinel fault;
those are failures, not acceptable results.

## Return these results

- Board marking/revision, detected chip/flash, run URL, source SHA and image SHA256.
- Baseline console result and the complete ML-DSA acceptance/rejection results.
- Elapsed time and `main_stack_unused_bytes`; the main stack is configured to
  49152 bytes. Measure spare stack on the full exercised test, not just at boot.
- Resets, USB problems or exceptions. Do not include private credentials.

Hardware results apply only to that exact image and board. A working baseline
and verifier are the first gate; PSRAM validation and real Zephyr networking with
hybrid TLS and certificate verification remain separate follow-on work.

See [general image provenance and limitations](esp32-images.md).

Assisted-by: Briar.
