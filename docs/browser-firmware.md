# Browser firmware installer

The GitHub Pages test hub programs development ESP boards over Web Serial.
Choose **Program latest**, then select the board's USB serial port. A data cable
and an OS-supported USB/serial driver are required. Desktop Chrome or Edge is
recommended. Safari/iOS are unsupported; other browsers need Web Serial support.
HTTPS (or localhost for a preview) is required. The browser permission chooser
cannot be automated away. Close other serial tools before programming.

## Matrix and source inspection

ESP32-DevKitC, ESP32-S3-DevKitC and ESP32-C3-DevKitM each have baseline boot and
ML-DSA-44 signature-verification profiles. These are **not TLS firmware** and
have not yet passed physical-board acceptance. A chip-family match cannot prove
the exact board model or pin layout: select the matching physical board.

Each available image links to its immutable source commit, the actual compiled
`zephyr.config`, its build manifest (including upstream revisions and SHA-256
digests), and the exact GitHub Actions run attempt. Configuration and notices are
copied from that same verified artifact, never reconstructed from current main.
Notices sit beside the image; see `LICENSE` and `THIRD_PARTY.md` in its directory.
Every available firmware image also links its exact SBOM, CBOM, provenance,
expected crypto-test claims and a self-contained evidence ZIP. URLs bind the run,
attempt and bundle digest; evidence is not reconstructed from mutable main.
Save downloads for long-term retention: the current Pages deployment is not a
permanent archive. [Inventory scope and verification](inventories.md) explains
the separate software, crypto, hardware-test and vulnerability-assessment limits.

LOLIN D1 mini hybrid HTTPS remains disabled until its target build, complete
multi-segment flash layout and wolfSSL/SDK binary-distribution and corresponding
source checks are complete. No placeholder binary is offered.

## What “latest” means

On a trusted main firmware workflow completion, Pages automatically regenerates
the matrix from that workflow's newest main run. It does not choose an older
successful run when the newest run is pending, failed or unavailable. Publisher
checks bind all required jobs to organisation runner139, group1. PR artifacts
and forks are never offered. The publisher executes no downloaded artifact code.

At a user's click, the browser fetches the catalogue without its cache, queries
GitHub for the newest main run/attempt, and checks for relevant source changes
since that build. It downloads one versioned snapshot and verifies every image's
SHA-256 before opening the serial port. After chip/security/flash-capacity checks,
it repeats the freshness checks immediately before writing. A newer build or
source revision stops programming until a fresh successful build is published.
GitHub API errors, offline operation, an incomplete source comparison and rate
limits fail closed. Anonymous GitHub API limits may require waiting before retry.

Latest is defined at the final pre-write check. A build arriving during the
write does not replace segments mid-write or trigger another flash. There is no
automatic background programming. Source comparisons accept unrelated newer main
changes (such as documentation) but refuse changed build inputs.

## Flashing and verification

Programming progress, errors and transfer-verified completion appear directly
beneath the selected board's **Program latest** button. Detailed programming and
firmware output remains in the shared serial console below the board matrix.

The installer refuses unsupported secure-boot/encrypted boards and never changes
security settings, burns fuses or requests full-chip erase. It overwrites the
selected image sectors, which can destroy existing firmware/data in those sectors;
this is not a backup tool. Flash size/frequency/mode headers are kept unchanged.
SHA-256 verifies the published download; stub MD5 readback verifies transfer, not
publisher authenticity. Trust rests on the HTTPS site, repository and build
controls, not MD5. Runtime packages are pinned by SHA-512 and self-hosted with
their licences: esptool-js0.7.1 (Apache-2.0), @noble/hashes2.4.0 (MIT).

After programming, open **Serial console · 115200 baud** to inspect firmware
results. The bounded log lives only in this tab, with no storage or upload. Do not
print secrets. A verified flash is not a boot, signature-test or PQC-TLS pass.

## Reproduction without hardware

```sh
python3 -m unittest discover -s tests -v
node --test tests/installer.test.mjs
python3 firmware_site.py --offline --output /tmp/pqc-site-preview
python3 -m http.server 8000 --directory /tmp/pqc-site-preview
```

The offline preview downloads only integrity-pinned browser dependencies, offers
no firmware, and never opens a device. Production publication runs on the admitted
DD runner via `.github/workflows/pages.yml`; no local firmware compilation occurs.

Assisted-by: Briar
