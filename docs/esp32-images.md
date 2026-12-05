# ESP32 test images from self-hosted CI

The **ESP32 test images** workflow builds this matrix on the existing Dynamic
Devices organisation runner. There is no GitHub-hosted or local-workstation
cross-build fallback. The build jobs have not run a physical board merely by
producing a binary.

| Target | Zephyr board | Profiles |
| --- | --- | --- |
| ESP32-DevKitC, primary CPU | `esp32_devkitc/esp32/procpu` | baseline; ML-DSA-44 verification |
| ESP32-S3-DevKitC, primary CPU | `esp32s3_devkitc/esp32s3/procpu` | baseline; ML-DSA-44 verification |
| ESP32-C3-DevKitM | `esp32c3_devkitm/esp32c3` | baseline; ML-DSA-44 verification |
| ESP32-S2 Lolin Mini reference / XTVTX candidate | `esp32s2_lolin_mini/esp32s2` | baseline; ML-DSA-44 verification; USB CDC console |

For the S2 Mini, use the [specific download, native USB and test instructions](s2mini-pqc.md).
XTVTX compatibility and advertised PSRAM have not been verified on hardware.

Other modules/flash layouts need their own validated board configuration. Do
not flash these binaries to an ESP8266, an ESP32 secondary CPU, or an arbitrary
ESP32-family board because its product name looks similar. No PSRAM is required
or enabled by these profiles.

## What these images test

**Baseline:** boots the Zephyr application, reports stack information where
available and prints `RESULT: PASS`. This is a boot/resource baseline, not a
cryptographic test.

**ML-DSA-44:** verifies a public synthetic test fixture five times; rejects a
tampered signature/message, wrong public key/context, truncated, oversized and
empty signatures. It reports elapsed time and a main-stack watermark. The
fixture's signing key is generated in disposable host-process memory and never
exported. Images contain only the public key, signature and message.

These are **not firmware secure-boot or OTA implementations**, and they do not
connect to Wi-Fi, HTTPS or MQTT. They contain no network passwords or private
server credentials. The [native simulator](zephyr-simulator.md) currently tests
the servers using host OpenSSL; that backend cannot run on an MCU. A maintained
embedded TLS integration supporting **both** X25519MLKEM768 and ML-DSA-65
authentication is still needed before positive ESP32 HTTPS/MQTTS images exist.
The strict server policy must not be weakened to make a demonstration connect.

## Build and artifact provenance

The source revisions are the repository's exact candidate, Zephyr
`41d10b59730406bbab4ca9f1fbbe9e96aafb4966` (v4.5.0), and Dilithium reference
`d35ba3fe5449bee3e6d43e1f296c3ca818bd36be`. The official Zephyr CI image is
digest-pinned to its Linux/amd64 manifest and supplies SDK1.0.1. Preparation
creates its Python environment only inside the disposable job workspace.

Only the S2 Mini applies the documented [USB backport](s2mini-pqc.md#zephyr-version-and-usb-backport).
Its source patch files and hashes are included in each S2 artifact and manifest.
Other boards use unmodified release sources. The full matrix rebuilds after a pin update.

Each board produces an artifact named `pqc-<board>-<source-head>`, containing
`baseline/` and `mldsa44/`. Each profile has:

- `zephyr.bin`, `zephyr.elf`, `zephyr.map`, and the effective `zephyr.config`;
- `manifest.json`: exact board/profile, source/module/toolchain identities,
  flash offset, binary size, static writable-section size and configured stack;
- `SHA256SUMS`, original/upstream licence notices and, for ML-DSA, the public fixture.
- Build-bound `sbom.spdx.json`, `cbom.cdx.json`, `provenance.json` and `claims.json`.
  See [inventory coverage and validation](inventories.md). These are curated
  inventories, not exhaustive linked-code discovery or hardware acceptance.

Static section sizes are not peak runtime RAM measurements. `hardware_tested`
and `pqc_tls` are explicitly false in build manifests. A failed/missing matrix
job is not a successful build, and a passing build is not a hardware result.

Artifacts are retained for 14 days; they are not permanent signed releases.
Record the run URL, source SHA and checksums when keeping an experiment result.

## Download and verify

Open the repository's **Actions → ESP32 test images**, select a successful run,
check its source SHA, and download the artifact for your exact board. GitHub may
require sign-in for artifact downloads. With an authenticated GitHub CLI:

```sh
gh run list --repo DynamicDevices/pqc-testing --workflow esp32-images.yml --limit 5
gh run download RUN_ID --repo DynamicDevices/pqc-testing --name pqc-esp32s3-SOURCE_SHA
cd baseline
sha256sum -c SHA256SUMS
```

Replace RUN_ID/SOURCE_SHA from the selected run; do not guess them. Read
`manifest.json` and confirm the board and profile before using any binary.

## Run on your own development board

Only use explicitly designated disposable development hardware with a recovery
route and a backup of anything you need. **Simple Boot is an unsigned development
layout, not a replacement for production secure boot.** It overwrites the image
at the stated flash offset. Do not use it on a customer device or on a board
whose secure-boot/flash-encryption policy you have not checked. Never burn eFuses,
disable verification, force an incompatible image or erase the entire flash to
make this experiment run.

Install a compatible esptool (the build uses5.2.0) in an isolated Python
environment. Connect the exact board by USB and start with its baseline image.
From that profile directory, after checksum verification, use the matching
command; adjust only the serial port for your machine:

```sh
# ESP32-DevKitC baseline: Simple Boot starts at 0x1000.
esptool --chip esp32 --port /dev/ttyUSB0 write-flash --flash-mode dio --flash-size detect 0x1000 zephyr.bin

# ESP32-S3-DevKitC baseline: Simple Boot starts at 0x0.
esptool --chip esp32s3 --port /dev/ttyUSB0 write-flash --flash-mode dio --flash-size detect 0x0 zephyr.bin

# ESP32-C3-DevKitM baseline: Simple Boot starts at 0x0.
esptool --chip esp32c3 --port /dev/ttyUSB0 write-flash --flash-mode dio --flash-size detect 0x0 zephyr.bin
```

Choose **one** matching command, not all three. Check the actual manifest offset
against the command. If the board needs BOOT/reset sequencing, follow its official
instructions; do not change security settings. Open the board's configured UART
console at **115200 baud** and reset. USB/JTAG endpoints and serial-port names
vary by board; these profiles use the board's default console.

The baseline should end with `RESULT: PASS`. Then repeat the verification and
flashing process using the same board's `mldsa44/` directory. Every acceptance
and rejection line must say PASS, followed by `RESULT: PASS`. A reboot, watchdog
reset, missing result or stack fault is a failure/incomplete run, never a pass.

Keep board/module/flash/PSRAM details, artifact/run/source IDs, full test verdicts,
elapsed time and stack watermark with your results. Hardware measurements are
valid only for that board/configuration. Do not include production credentials
in public logs. This repository's CI does not connect to or flash hardware.

## Maintainer dispatch and runner safety

The workflow targets the named Linux/X64 DD organisation runner and independently
checks its registered runner ID against authenticated Actions job metadata. It
does not infer absence from the repository-level runner inventory. A mismatch,
missing Docker/toolchain prerequisites or insufficient headroom is a failure,
not permission to install host packages or use hosted fallback.

Main-source builds run on relevant protected-main changes or manual dispatch
from main. To validate a ready, locally reviewed same-repository PR candidate,
Alex's admitted account explicitly applies the `build-esp32` label. PR changes
do not automatically rebuild merely because an earlier revision had that label;
review the new revision and explicitly dispatch it again. Public-fork jobs and
`pull_request_target` are excluded from this persistent runner. Offline CI uses
the same self-hosted route and similarly excludes public-fork code.

Each board builds its two profiles sequentially; board jobs are serialized.
Only the job-owned workspace is mounted into non-root, read-only-root containers,
with no devices, Docker socket, host credentials or added capabilities. Dependency
fetching uses the network; compilation has no network. Independent in-container
timeouts bound workloads even if the outer client fails. Cleanup stops only the
exact job-owned containers and removes their disposable workspace, never shared
runner installations, image caches or other jobs.

This limits the container workload but is not a general security boundary for
arbitrary public workflows: the outer runner's existing Docker access is powerful.
Keep trusted-source dispatch, repository protection and approval requirements.
Do not grant public-fork jobs access to the shared runner. Other organisations
replicating this setup must bind their own isolated runner identities, approved
maintainers and repository policies rather than removing the executor checks.

Assisted-by: Briar
