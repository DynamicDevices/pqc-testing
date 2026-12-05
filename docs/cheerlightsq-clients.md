# CheerLightsQ embedded clients — development

## Delivery checkpoint — 5 December, experimental web flasher ready

Alex's current delivery request is the experimental ESP32-WROOM client on the
CheerLightsQ static page with browser flashing, serial colour output and
USB-local RAM-only Wi-Fi setup. Ready to flash does not require prior physical
colour reception; hardware acceptance remains pending. ESP8266 is unsupported
by the selected strict-PQC stack, not a classical substitute.

PR https://github.com/DynamicDevices/pqc-testing/pull/26 merged non-admin after
exact-head client validation47455944887 and required CI47455949082 passed,
fresh live grant and actual current-base/protection checks. Merge source:
`9c4b51b9f60fff1263c2c7c9499e535ce41c8ef6`.
Main image run https://github.com/DynamicDevices/pqc-testing/actions/runs/47457227751
SUCCEEDED. Expanded artifact is downloaded at
`/tmp/cheerlightsq-main-image-47457227751/cheerlightsq/`.
All23 output/evidence files passed archive/receipt/source/image/layout/inventory
semantic validation; actual SPDX2.3 and CycloneDX1.6 documents passed the pinned
official schemas. Image layout is4MiB, parts26160/3072/865056bytes at0x1000/8000/10000.
Physical execution remains false. Do not reread the completed image run.
Final publication https://github.com/DynamicDevices/pqc-testing/actions/runs/47457845735
SUCCEEDED on runner139/group1 for the exact merged source. Served catalogue now
has available esp32-cheerlightsq/run47457227751. Actual installer freshBuild
accepted the latest eligible main build and current-source comparison.
All12 served downloads checked against the accepted main artifact and evidence
ZIP; actual served SBOM/CBOM passed pinned schemas and exact-image semantics.
Evidence SHA256:
`9652d595a13fbd5dec67363080a810547de5253cb4ac859e6281bd95e65eee44`.
Served installer/flasher/setup scripts match reviewed source. Fresh browser
navigation verified visible SBOM/CBOM/provenance/evidence links, enabled Program
latest and115200 serial controls, Wi-Fi form locked until board setup readiness,
masked/autocomplete-off password field and the fully loaded selected hero.
No USB port was opened and no Wi-Fi input supplied; physical acceptance pending.
Ready link: https://dynamicdevices.github.io/pqc-testing/cheerlights/.
Readiness heartbeat deleted after notification; no further automatic checks.
Exact integration self-review: `/tmp/cheerlightsq-client-review-aa39167.md`.
Alex explicitly requested that the final delivery record be committed and
pushed. This is documentation-only; preserve the verified firmware inputs and
image identity rather than rebuilding just to update the record.

### Programming and Wi-Fi setup

Use desktop Chrome/Edge at the ready link. Select **Program latest**, then
**Open serial console · 115200 baud** and the ESP32 USB port. If Wi-Fi fields
remain disabled, press the board's **RESET/EN** button with the console open.
They unlock only after `CQ_SETUP_READY`; entering Wi-Fi before that is deliberately
blocked. Enter credentials locally on the page, never in chat. Power cycling
requires setup again because credentials remain only in RAM.

Alex reported positive acceptance after these instructions. No exact-image
serial transcript was supplied, so this is not recorded as measured physical
TLS/colour/peak RAM acceptance. Preserve that distinction for future testing.

Accepted metadata export: https://github.com/DynamicDevices/pqc-testing/actions/runs/47453990259
SUCCEEDED for source `d85ad5d8c33ab921db6f04dad8c418a2b2955c6f` on runner139/group1.
Reuse its accepted reports/notices/build metadata retained in
`/tmp/cheerlightsq-report-47453990259/cheerlightsq-esp32-feasibility-d85ad5d8c33ab921db6f04dad8c418a2b2955c6f/`.
Metadata ZIP/member hashes match the report. Actual927 compilation units contain
no compiler plugins or test/helper sources. Generated config selects picolibc;
libc/libm/libgcc and C++ runtime paths use the pinned ESP32/no-rtti sysroot.
Notice corpus matches the reviewed466-file bundle. Do not reread completed runs.
Alex explicitly reaffirmed both SBOM and CBOM are required: include downloadable
SPDX2.3 `sbom.spdx.json` and CycloneDX1.6 `cbom.cdx.json`, bound to this exact
three-segment image/configuration, plus provenance/claims and evidence ZIP.
Source generation, archive requirement and installer download links are present;
actual published documents/links are verified above.

Eligible export is implemented under a pinned runtime/notice review:
`docs/cheerlightsq-licences.md`. Its receipt binds notice corpus, config, map and
compilation commands, and publisher recomputes it rather than trusting a flipped
flag. Inventories include identified target C/GCC runtimes and receipt provenance.
Main alone stages the validated expanded `cheerlightsq/` Actions artifact;
topic runs still expose diagnostics only. Main image is retained/published, not flashed.
Current-main integration passes189 Python tests with official pinned schemas,
no skips: `/tmp/cheerlightsq-current-main-tests.log`. All59 JS tests pass:
`/tmp/cheerlightsq-eligible-js-tests.log`.
Current base `ee1d1ac6903cafac5286a61c8276fafc7946bfa0` is merged, preserving
SSH/main work; the sole overlap was the static-file test allowlist, resolved by
retaining both features. Self-review completed, honestly not independent review.
Next user step: desktop Chrome/Edge, Program latest, open the115200 serial console,
then enter Wi-Fi locally after CQ_SETUP_READY (RESET if needed). Only actual
exact-image serial TLS/subscription/colour evidence can establish physical success.
Workspace retained for Alex's forthcoming bench test/debugging, not automatic
continuation. Earlier CI history was removed under separately signed cleanup;
current main/Pages results and local accepted evidence remain retained.
Preserve strict TLS, protected CI/merge and trusted-current-main publication.
Physical TLS/colour/peak RAM acceptance remains pending.

## Prior export diagnostics (superseded by the checkpoint above)

Export run47446599416 (source559ba09) FAILED after successful compilation:
packaging rejected the generated SDK configuration. Decisive log:
`/tmp/cheerlightsq-export-failed-47446599416.log`. Do not reread that run.
The pinned SDK's `MBEDTLS_TLS_ENABLED` unconditionally selects TLS1.2,
overriding the client's explicit TLS1.2=n. Runtime already required TLS1.3
min/max, but the packaging guard correctly rejected compiled TLS1.2 support.

Concrete correction: a hash-pinned, task-local copy of the SDK TLS Kconfig
removes only that unconditional select, preserving every other option and
the default. The vendor wrapper includes that copy; original dependencies
remain pinned, and integrity validation allows only that exact wrapper change
and exact generated Kconfig hash. Packaging/compile rejection of TLS1.2 stays.
The adapter hash is bound into the report, manifest and provenance. Real pinned
input transformation reproduced SHA256
`affe0301aaf503e706d1dbf9ef0a6b42f23844358c0821a7a0cdf71d180c967b`.

Independent local browser check passed: the page renders the experimental
client/serial section, explicitly says ESP8266 unsupported, reports absent
metadata without a stale fallback, and keeps Wi-Fi setup disabled before
`CQ_SETUP_READY`. No USB or Wi-Fi inputs used; this is not served-main or
physical acceptance. Preview serves only `site/` on127.0.0.1:8765, exec
session20323. Alex's selected festive hero is committed asf557663, uncropped
above the introduction; AndySC's separate story art is preserved. Preview:
`/tmp/cheerlightsq-hero-preview.png`. Page tests pass; no served-main claim.

Local signed commit `bb5b6a0`: CA changes now trigger the client
workflow; regression added to `test_cheerlightsq_client.py`, all15 affected
tests pass. Briar self-review confirms this only extends the existing trigger
paths; executor, isolation, freshness and publication controls are unchanged.
This accompanies the concrete SDK configuration correction, not an unchanged
rerun of the failed export.

Additional local packaging correction parses the actual ESP-IDF partition
table at assembly and publication intake, not just its hash/offset. It requires
the declared NVS/PHY/factory layout, zero provisioning flags, application
bounds, the IDF-format MD5 record and erased padding. Format checked against
the pinned IDF `gen_esp32part.py`; MD5 is corruption detection, not authenticity.
Negative tests include a wrong table with valid recomputed table MD5 and
matching compile-report SHA256. All167 host tests pass with pinned official
schemas and no skips. Evidence: `/tmp/cheerlightsq-partition-tests.log`.
Briar self-review: existing image hashes,
trusted-source, licence, freshness and device-security gates remain intact.
The earlier native TLS proof is reusable for unchanged native sources. The
new target configuration needs its own admitted-runner export result.

`stage_distribution` now prepares the required expanded Actions artifact
directory from an already-cleared archive. It first runs the full strict
archive validator, then writes only its fixed `cheerlightsq/` members into a
new private directory. It refuses uncleared candidates, wrong source heads,
existing output directories and symlinked parents. Synthetic tests round-trip
the staged directory through the real publisher reader. This helper is not
wired to the build yet and never marks a candidate distribution-eligible.
Candidate export remains job-local, with no firmware upload.

All172 host tests pass with pinned official schemas, no skips:
`/tmp/cheerlightsq-tls13-tests.log`. Briar self-review checked strict rejection,
exact adapter integrity and provenance binding; not independent review.
Run47450484295 (source2368aaef4568459ba335e8b920ee861e90df15d5) FAILED after
successful compilation; TLS1.2 rejection no longer failed. Decisive saved log:
`/tmp/cheerlightsq-export-failed-47450484295.log`. Packaging's broad security
prefix check confused IDF secure-boot capability/preference metadata with
enabling provisioning. Pinned bootloader Kconfig defines four exact metadata
flags: V1_SUPPORTED, V2_RSA_SUPPORTED, V2_ECC_SUPPORTED and V2_PREFERRED.
Only those are now permitted; real and unknown secure-boot/encryption flags,
external RAM, TLS1.2, and all existing device-security gates remain rejected.
The generated config is checked before cross-compilation and again afterwards.
On packaging failure only the available report/notices are preserved; the job
still fails, and candidate images remain private/disposable. All175 host tests
pass with pinned official schemas; Briar self-review, not independent review.
Evidence: `/tmp/cheerlightsq-config-preflight-tests.log`.

Corrected source pushed: `6f9057a6ab3a6d45ce8f05f1e908fa4e4482cc7e`.
Current export: https://github.com/DynamicDevices/pqc-testing/actions/runs/47452020336.
Startup validated runner139/group1, successful checkout and the isolated client
build step in progress. The quiet readiness heartbeat tracks this exact source
and run; no source or image publication acceptance yet.
Do not reread completed runs, dispatch duplicates or poll between wakes. On success
inspect its actual notice/report evidence, finish eligible export, self-review,
required CI/protected merge and trusted-current-main Pages verification.
Earlier experimental history below is not the current delivery state.

Alex requested an ESP32-WROOM-32 client that can be programmed from the
CheerLightsQ page, connects to the shared broker and prints received colours
on serial (no onboard LED), plus an ESP8266 image.

## Acceptance, in order

1. Establish strict embedded TLS feasibility: TLS 1.3, X25519MLKEM768,
   ML-DSA-65 server/chain authentication and CA/hostname validation. Measure
   actual target memory; retain classical/wrong-name/untrusted-CA rejection.
2. Subscribe to `cheerlights` using the existing deliberately public demo
   identity over direct MQTTS 8890. Accept only the documented bounded UTF-8
   colour names and print them on serial at 115200 baud. Reconnect safely;
   malformed messages and connection errors are not passes.
3. Offer distribution-eligible ESP32 and ESP8266 client images from the
   CheerLightsQ page, with verified complete flash layouts, image-bound
   inventories/evidence and USB-serial Wi-Fi setup. Preserve existing baseline
   and signature-test images. No firmware baked with Wi-Fi credentials.
4. Verify the served installer, then observe an actual colour received on
   the designated ESP32 with the exact image hash recorded. Building,
   transferring an image or a native-host test is not physical acceptance.

Proposed setup default: Wi-Fi credentials and initial time supplied locally
over USB, held in runtime memory only. Power cycling requires setup again;
credential persistence needs an explicit user choice rather than silent NVS
storage. No secret values in chat, logs, images, CI or public evidence.

## Current state

Implementation started from main `400e7d6c5dda1e24886430c7db9260a3285dd6f8`.
Current step: Alex selected official Espressif `esp-pqc` after confirming no
commercial wolfSSL licence. The wolfSSL host proof below remains a separate
earlier interoperability experiment; it does not prove the new Mbed TLS stack.
The ESP32 compile-only build now passes on admitted runner139: run
[`47437887455`](https://github.com/DynamicDevices/pqc-testing/actions/runs/47437887455),
source `4e51309659b604a659a28f07ef344d0ee2d074cc`.
It produced only a feasibility report, not downloadable firmware.
No client page publication or device test has taken place yet.

Selected dependency candidates: `esp-pqc`
`37953195672cbc7502b06fc845fc9219627f31fd`; its bundled Mbed TLS
`3deef6a6ef81952c9468419fccd543f9caaebdb6` and liboqs
`d9459ff25b8fd6181189ef3ace0e86f206d64dd8`; ESP-IDF6.0.3
`76f5dedd9950a3012fee8fb7d5586df21fc67802`; cJSON1.7.19
`c859b25da02955fef659d658b8f324b5cde87be3`. Compiler container is the
linux/amd64 `espressif/idf:v6.0.3` digest
`sha256:01ab23e20744721378d1dd9d0fff4fe15e2edd8bd5cdaf02d24597f4ade05a1e`.
These are source pins, not proof of final suitability or distribution clearance.

The upstream PQC fork reports Mbed TLS4.1.1 and predates the November2026
security fixes. Official Mbed TLS4.1.2 is commit
`8808d31cdffb1a2c82645a531a96a0f26dd3e8c3`. A read-only merge-tree experiment
found OID and vendored/submodule-layout conflicts; there is no clean automatic
security upgrade. A task-local, reproducible maintenance integration is now
prepared by `ci/esp_pqc_security.py`: root4.1.2 changes and TF-PSA-Crypto
`6315e1554bc28fddeb1d8ef7646fc06a5da6aa8e`, preserving Espressif's port hooks
and PQC extensions. It combines the OID/C++ linkage additions and adopts the
upstream corrected prime sieve instead of the vendor's older optional sieve.
Test-framework gitlinks and the unused native ML-DSA submodule are excluded;
the build explicitly rejects compiling that native driver. This client uses
the separately pinned liboqs backend.

A fresh local source-only reproduction succeeded with exact merged tree
`c8881cfbd582e7fb9b4863085382243b7e613095`. Its first target compile exposed
an orphan closing preprocessor directive from the replaced vendor sieve.
That directive is now removed explicitly and regression-tested for conditional
balance. That compile-only tree was `2d2c58f26201811a317b5447a6b532728cb0850d`.
The successful target build used that corrected tree. Source reproduction and
compilation do not establish cryptographic review or vulnerability clearance.
Validate these changes before network/device acceptance or
downloadable firmware. The job deliberately exports only a
compile/layout report with `distribution_eligible=false`, not firmware images.

ESP32 source: runtime-only UART Wi-Fi/time setup, strict TLS1.3 group and
signature allowlists plus ML-DSA-65-only X.509 profile, exact-topic QoS0 MQTT,
serial colour output, keepalive, bounded socket waits, memory diagnostics and
capped reconnection backoff. No LED code or full-chip/NVS erase. ESP8266 has no
support in the selected Espressif stack and remains explicitly unavailable.
Page setup integration, inventories and physical proof remain outstanding.

Initial source checks:144 Python tests completed with one pre-existing official
schema test skipped (`PQC_SCHEMA_DIR` unset); all37 JavaScript tests passed.
The14 new native tests cover protocol handling, runner/workspace guards and
image layouts. Repository-local Briar self-review caught and corrected a
missing C standard header, ineffective symlink check, a test fixture missing
run identity, and ESP-IDF6's removal of the old built-in JSON component (now
using explicitly pinned cJSON). This is not independent review, a successful
target compile or final delivery review.

## First target build and correction

Run `47431727217`, source `79fa4367124d9f55d6fe5735bd62816009d1dccb`, ran on
the authenticated runner139 and compiled the dependencies. Client compilation
failed because the IDF override exported stock TLS headers ahead of the bundled
PQC headers: the required group/signature constants were consequently absent.
Saved local failure: `/tmp/cheerlightsq-first-ci-failure.log` (not for publication).

The application adapter now maps only stock TLS-tree include paths to their
bundled equivalents, preserving ESP-IDF port paths. Configuration is separate
from compilation so a new compile-commands guard rejects mixed stock/PQC paths
before compiling. The corrected candidate also applies the deterministic
security maintenance preparation described above. No failing build is counted
as firmware or embedded-PQC acceptance. Neither build emits distribution images.

Run `47433980015` (source `0173995b8c6bf33755103c38680b7f9497bd95eb`)
passed configuration, dependency preparation and header checks, then failed at
the orphan `#endif` in the maintenance-merged bignum source. The targeted fix
above also adds a host regression for preprocessor conditional balance. Saved
local failure: `/tmp/cheerlightsq-second-ci-failure.log`.

Run `47435506679` (source `707af9661af1df60b56cc1a498351f1e1550f4c7`)
compiled the corrected sources and reached final linking. It failed on unresolved
liboqs symbols. The link command placed liboqs before the bundled TLS and crypto
archives, and the vendor component linked it only through the wrapper. The
application now explicitly links the actual `mbedtls` and `tfpsacrypto` consumers
to the `oqs` target; no linker bypass, algorithm fallback or disabled check.
Added a host regression for those target dependencies. Local source self-review
of this fix is not independent approval or successful target acceptance.
Saved local failure: `/tmp/cheerlightsq-third-ci-failure.log`.

Run `47436616814` (source `59a7062d73df3a4cbebc8a34a6b75207647e7a9a`)
failed at CMake generation: adding TLS->oqs target edges closed an IDF component
cycle through liboqs OBJECT libraries, which CMake forbids. This supersedes the
direct-target-edge correction above.

The new `cmake/LinkPqcArchives.cmake` adapter groups the exact TLS, crypto and
liboqs archive paths only at the final executable link. Executable-only build
dependencies ensure archives exist before linking; no TLS->oqs usage dependency
is exported. It uses ordinary GNU archive rescanning, not unresolved-symbol
suppression, whole-archive or weakened cryptography. A native CMake/C regression
fixture reproduces the old OBJECT-library cycle, verifies that configuration
rejects it, then configures, builds and executes the corrected graph. This is
host linkage evidence, not an MCU build or TLS acceptance. Local self-review
also caught the need for explicit executable build dependencies, now covered by
that native fixture. Saved failure: `/tmp/cheerlightsq-fourth-ci-failure.log`.

### Successful target compile and remaining connection checks

Run `47437887455` completed successfully. Its retained report is
`/tmp/cheerlightsq-report-47437887455/feasibility.json`.
The checked 4MiB layout contains bootloader at `0x1000` (26160 bytes), partition
table at `0x8000` (3072 bytes), and application at `0x10000` (883792 bytes).
Application SHA-256:
`a62b5eebe1849109e34b42e04992772806e4691d114889e3819730bac9d49e85`.
No image was retained/published; distribution, physical execution, PQC-TLS
interoperability, peak runtime memory and colour reception remain unaccepted.

`ci/cheerlightsq-native/` is a new, uncommitted native-host fixture for the
maintained Espressif Mbed TLS/liboqs source, separate from the earlier wolfSSL
proof. Host build uses checked-in generated files, two header-path forwarding
shims for vendor portable MPI/ECP sources, and keeps an enum-conversion warning
visible with compile-time equality validation. These are native-host adapters,
not changes to the accepted ESP32 source tree. Initial network checks did not
pass: CA parsing returned buffer-too-small and the empty-trust handshake failed
before certificate verification. Neither is a successful negative control.
Enabling ML-DSA public-key storage and the X.509 backend consistently in TF-PSA
and TLS translation units corrected native CA parsing and signature verification.
The handshake-transform failure was a maintenance integration gap: upstream
added an input-state guard, but vendor hybrid branches did not mark their inputs.
`ci/esp-pqc-hybrid-state.patch` now marks private/peer inputs only after successful
hybrid share generation/processing. It retains the upstream guard and every
error return. A clean source reproduction produced new maintained tree
`bd7ec42a3f13b4f0b8f6a70307fc45839031f16c`.

Native maintained-stack checks on 4 December2026 now show:

- Trusted CA/hostname: TLS1.3, X25519MLKEM768-only, ML-DSA-65-only verification,
  successful MQTT CONNACK and QoS0 subscription to `cheerlights` (exit0).
- Wrong hostname: certificate rejection, CN-mismatch flag4 (exit66).
- Empty trust store: certificate rejection, untrusted flag8 (exit66).

Native MQTT reads now handle WANT_READ/WANT_WRITE and session-ticket events;
the firmware already handles these events. No network error counts as a
negative-control pass. These host checks are not target RAM/stack measurements
or hardware acceptance. A new ESP32 target build is required for the updated
maintained tree before any image distribution. Native build directory
`/tmp/cheerlightsq-native-47437887455`, logs
`/tmp/cheerlightsq-native-{configure,build}.log`.
Target runtime verification and page integration are still required.

Local Briar self-review of this repair checked successful-operation state
markers, preserved upstream guards, exact clean-tree reproduction, native
certificate controls and MQTT event handling. All150 host tests completed with
one existing schema skip (`PQC_SCHEMA_DIR` unset). This is self-review, not an
independent cryptographic audit or target acceptance.

Updated compile-only run:
[`47441604602`](https://github.com/DynamicDevices/pqc-testing/actions/runs/47441604602),
source `9306b47f74dc7be90ce4b3934b6b150ab35d4796`. One-time startup observation
confirmed runner139/group1, checkout successful, and the isolated compile step
in progress. Run completed successfully; retained report:
`/tmp/cheerlightsq-report-47441604602/feasibility.json`. It confirms maintained
tree `bd7ec42a3f13b4f0b8f6a70307fc45839031f16c` and the same safe 4MiB
three-segment layout. Application size883840 bytes, SHA-256
`5277e106ee27884bb656da9b10ae9973a4e4f471cfa571a6431e76918f525db9`.
Bootloader SHA-256
`e848907308b139a476d42e0df01ce07f345665cd0a9bb840c46ca3c6f2738c16`;
partition table unchanged. No build is running; do not reread completed runs.
No client binaries have been retained, published or flashed. Target runtime
RAM, handshake, negative controls and colour receipt remain unmeasured.

Initial pinned-source licence checks: Mbed TLS and TF-PSA root `LICENSE` files
explicitly offer Apache-2.0 OR GPL-2.0-or-later; Apache-2.0 is an available route,
not an obligation to take GPL. liboqs `LICENSE.txt` is MIT with explicit
third-party exceptions; selected ML-DSA portable source declares
Apache-2.0 OR ISC OR MIT. This is not a completed transitive/image-bound licence
audit: collect the exact compiled-source and linked-archive notices, including
SDK/Wi-Fi and selected ML-KEM/backend files, with the release inventory before
distribution. Do not copy the earlier wolfSSL commercial/GPL blocker to this
different stack.

Next implementation boundary: extend the existing publisher and installer for
the exact ESP-IDF bootloader/partition/application layout, preserving existing
single-image targets, checksums, freshness and device-security gates. Current
`site/installer.js` accepts only `firmware.bin` and explicitly requires one part;
the new client cannot use that path unchanged. Integrate USB-local RAM-only
Wi-Fi setup separately; no private Wi-Fi input is needed yet.

Installer preparation now adds an explicit policy-selected `esp-idf-esp32-v1`
layout: bootloader at0x1000 (ends by0x8000), partition table at0x8000 (ends
by0x9000), factory app at0x10000 (at most0x300000 bytes), exactly4MiB flash.
Only the three fixed snapshot filenames are accepted, every segment is hashed
before opening serial, and NVS/PHY sectors are excluded. Existing targets still
require their original single `firmware.bin`; a catalogue cannot opt into the
new layout without matching target policy. Freshness/device-security/readback
checks and no-full-erase behavior are retained. Progress accounts for all
segments instead of restarting for each. All52 JavaScript tests pass, including
missing/reordered/oversized/corrupt segments, policy mismatch and a newer build
during device detection. Briar self-review checked these boundaries.

This support is dormant: no target policy, page button, publisher or client
catalogue entry has been enabled. Next implement the ESP-IDF publisher/inventory
adapter with explicit sdkconfig and full-layout provenance; do not relabel an
IDF image as Zephyr. Reuse accepted native/target compile evidence; the installer
change itself does not require another firmware cross-build. Retained binaries,
image-bound notices/inventories and physical acceptance remain outstanding.

Alex explicitly requested publication for his own browser-flash/serial test.
Publish an experimental ready-to-flash client, not a claim that physical
acceptance has already happened. Wi-Fi still enters locally over USB only.
No ESP8266 image is supported by this stack.

`firmware_inventory.py` now supports a distinct CheerLightsQ ESP-IDF profile:
ESP-IDF/esp-pqc/Mbed TLS/TF-PSA/liboqs/cJSON sources, maintenance-tree identity,
sdkconfig hash, all three segment hashes/lengths/offsets and layout digest.
SPDX output records include ELF/map/config and every flash segment; CycloneDX
records ML-KEM-768, X25519 and ML-DSA-65 with backend dependencies. Claims remain
built-not-hardware-executed with no observed controls. Existing Zephyr profiles
are preserved. All155 Python tests pass with the pinned official schemas at
`/tmp/cheerlightsq-official-schemas`, no skipped schema tests. Negative tests
cover segment tampering, missing/oversized/wrong-length parts and changed layout
or maintenance inputs. Briar self-review checked source identities, preserved
legacy formats and false acceptance claims. No image is published yet.

Immediate remaining publication work: add an isolated build export that
retains the exact three-part image plus notices/config/ELF/map and this evidence;
add strict ESP-IDF archive handling in `firmware_site.py`; then enable the
CheerLightsQ policy/page/USB setup, required CI/protected merge, current-main
build and trusted Pages publication. Do not query old successful compile runs.

Candidate packaging is now implemented in `cheerlightsq_artifact.py`, without
enabling publication or starting another build. It accepts only the five named
build outputs, matching compiled sdkconfig and explicit supplied notice files.
It checks pinned SDK/PQC/crypto/container/maintenance identities, exact source
revision, strict PQC settings and compile-report segment hashes/lengths/offsets;
refuses symlink outputs; normalizes only the three known flash filenames; and
creates self-contained inventories, manifest and checksums. No ambient files
or credentials are collected. Candidate packaging remains explicitly
`distribution_eligible=false`, not a licence or hardware acceptance verdict.
Tests exercise the complete ZIP/inventory bindings, mutated pins/segments/config,
missing notices and symlink rejection. All158 Python tests pass with pinned
official schemas and no skips. Briar self-review checked archive allowlisting,
report/config bindings and unchanged no-publication/no-hardware claims.

Next wire this packager into the isolated runner using explicitly reviewed
upstream notices, and add strict artifact consumption to `firmware_site.py`.
Neither new module is called by the existing build/publisher yet; there is no
new build or public download to inspect. Reuse earlier accepted compile results.

Publisher preparation now consumes explicit ESP-IDF artifacts via
`cheerlightsq_artifact.read_archive`, selected only by matching target policy.
It rejects candidate-only (`distribution_eligible=false`) packages, missing/
duplicate/unexpected archive members, symlinks, mismatched source/SDK/crypto
identities, hashes/checksum indexes, malformed layouts and inconsistent
inventories. Target configuration must be ESP32/4MiB with strict PQC and no
secure-boot/flash-encryption provisioning or PSRAM. All three segments enter the
catalogue; inspection links correctly use sdkconfig rather than zephyr.config.
No target has been enabled and no distribution gate has been waived.

All163 Python tests pass with pinned official schemas; all52 JavaScript tests
pass. Publisher tests cover synthetic eligible output, fail-closed candidate
output, complete catalogue layout, tampering, traversal, missing notices and
provisioning/PSRAM rejection. Briar self-review checked archive allowlisting,
preserved legacy paths and pre-serial validation. A synthetic catalogue fixture
initially omitted its output directory; that fixture was corrected before the
accepted test run. No new firmware job was started.

Next wire the isolated runner export and reviewed upstream notice collection,
including selected implementation notices/runtime exceptions as applicable;
then complete policy/page/USB setup and protected CI/current-main publication.
The packager intentionally still emits candidate-only status. Do not silently
change that flag as a substitute for the remaining distribution checks.

CheerLightsQ page integration is now prepared on this topic branch: the existing
friendly page embeds the shared flasher/live115200 console and filters its
matrix to the CheerLightsQ channel, never substituting signature-only images.
RAM-only Wi-Fi setup is disabled until the UART reports the exact client setup
protocol; setup goes only to the selected USB writer, supplies the browser UTC
clock, clears fields/buffer after sending, and never uses browser storage or a
network request. SSID/password limits use UTF-8 bytes and the complete JSON line
must fit the firmware UART buffer. Unexpected/overflowed UART lines and known
submitted secret strings are excluded from the rendered client console; known
TLS/MQTT/memory/colour messages remain live. Console close clears session state.
Existing root-page raw console behavior is unchanged.

All57 JavaScript tests pass, including protocol encoding/bounds, fragmented
setup readiness, visible TLS/colour messages, credential-like echoes, malformed
and oversized UART lines, and the existing page/channel/console integration.
Briar self-review checked USB-only credential flow, buffer limits, no implicit
Web Serial access and unchanged programming/security gates. No physical UART
or visual-browser acceptance has been claimed. No image policy/catalogue target
is enabled yet; the page correctly says the client is not published.

Next: isolated runner export/notice collection and distribution checks, then
enable the CheerLightsQ target/channel, complete CI/protected merge and trusted
current-main firmware/Pages publication. Verify the served page in a real
browser before claiming ready-to-flash; only Alex's designated-board serial
evidence can establish physical connection and colour reception.

Isolated-runner export is now wired: after the guarded compile it assembles the
exact candidate ZIP locally and collects complete available licence/copyright
texts from the verified SDK/PQC/MbedTLS/TFPSA/liboqs/cJSON roots and the pinned
compiler installation. Notice walking excludes .git, symlinks and unrelated
filenames; every explicit root must supply notices. Root licences and pinned
ML-KEM/ML-DSA implementation metadata enter THIRD_PARTY.md and the image-bound
package. The report records candidate/hash identities and notice records.
Only the report plus text-only dependency-notices.zip leave the runner; candidate
binaries remain job-local and are cleaned up. Distribution eligibility stays
false pending review of the actual notice/runtime evidence. No security gate
has been removed to retain or publish unchecked binaries.

All164 Python tests pass with pinned official schemas; all57 JS tests pass.
Full Python testing caught the new page module missing from the static-asset
allowlist and a story test banning crypto names everywhere. The asset is now
explicitly allowed, while detailed client crypto settings are inside a details
disclosure and the story remains jargon-free. Briar self-review checked root
binding, notice-only uploads, no private input collection and candidate status.
Next launch/observe this guarded export on admitted runner139, inspect its small
notice report/bundle after completion, then finish the distribution/target/page
publication gates. No old build needs rereading.

Current export build:
[`47446599416`](https://github.com/DynamicDevices/pqc-testing/actions/runs/47446599416),
source `559ba0942cd58a8fc2d5a7ba636117b322f30632`. Immediate startup validation
confirmed runner139/group1, checkout successful and the real isolated compile
step in progress. Hand build observation to the quiet readiness heartbeat;
do not make unscheduled repeated CI reads. Report/notices, not binaries, are
the only uploaded outputs. Next scheduled terminal observation should inspect
notice/runtime evidence or decisive failure logs before changing distribution
eligibility. Independent remaining source work is policy enablement, complete
UI verification and protected PR/current-main publication; do not claim readiness.

While that run is monitored by the heartbeat, independent source integration
now adds the real `esp32-cheerlightsq` target/channel and Pages completion hook.
It selects only cheerlightsq-client.yml and its admitted job, the explicit
ESP-IDF three-part layout, and includes embedded lab-CA and maintenance inputs
in freshness checks. Existing six signature/baseline targets and the blocked
ESP8266 prototype remain separate. Pages still deploys only trusted main;
uncleared/missing client artifacts remain unavailable rather than falling back.
This topic-branch policy/Pages/tests change does not launch a new firmware job.

The synthetic Web Serial UI test now covers the full flow: exactly one client
card, disabled setup before firmware readiness, USB JSON send, input/buffer
clearing, no setup network request, password-echo suppression, visible colour
output and port/lock cleanup. It waits on fake-port read events, not timers or
arbitrary microtask counts. All59 JS tests and164 Python tests pass (official
schemas enabled). Briar self-review checked policy/workflow identity and
unchanged main-only deployment/security gates. No physical test is claimed.

When preparing the final release/build-export change, also add the embedded
lab-CA path to cheerlightsq-client.yml push inputs so CA changes rebuild rather
than merely invalidate older images. Add the final package-upload shape as
`cheerlightsq/` files, not a ZIP nested inside an Actions ZIP: the publisher
expects the fixed profile directory. Do not start a redundant build just for
the policy/UI-test change while run47446599416 is being observed by heartbeat.

Earlier protocol and wolfSSL host sources (not a published client):

- `firmware/cheerlightsq/protocol.{c,h}`: allocation-free MQTT3.1.1 CONNECT,
  SUBSCRIBE, framing, acknowledgement and exact-topic/colour validation.
  Rejects retained/QoS>0/duplicate PUBLISH messages and malformed colours.
- `tests/test_cheerlightsq_protocol.py`: six native tests covering fragments,
  coalesced packets, bounds, acknowledgements and exact public credentials.
- `ci/cheerlightsq_host.c`: bounded native-host interoperability fixture,
  compiled only against an ML-DSA-65-only/no-classical-auth library. Uses the
  pinned public lab CA, hostname validation and only X25519MLKEM768.

Observed on 4 December2026:

- Native host: TLSv1.3, X25519MLKEM768; ML-DSA-65-only build; peer verified.
  Broker returned successful CONNACK and QoS0 SUBACK for `cheerlights`.
  Fixture does not publish or claim colour receipt.
- Wrong expected hostname: handshake rejected, wolfSSL error-322.
- Empty trust store (`-` CA argument, verification still enabled): handshake
  rejected, error-188. Loading the old classical CA fails before handshake;
  that failure is not counted as a peer trust-negative test.
- All136 Python tests completed successfully with one existing official-schema
  test skipped because `PQC_SCHEMA_DIR` was unset; the six new tests all ran.
  This does not constitute CI, schema, MCU memory or physical acceptance.
- Local self-review of the three new source files and test: no remaining
  identified finding. Not independent review or final delivery review.

Native reproduction, after checking out the exact wolfSSL pin below:

```sh
cd .deps/wolfssl
./autogen.sh
./configure --disable-shared --enable-static --disable-examples \
  --disable-crypttests --disable-benchmark --enable-tls13 \
  --enable-mlkem=768,make,dec --enable-mldsa=65,verify-only \
  --enable-curve25519 --enable-sha3 --enable-shake128 --enable-shake256 \
  --disable-rsa --disable-ecc --disable-dh --disable-oldtls \
  CFLAGS='-Os -Wno-error=unused-function -DWOLFSSL_MLDSA_VERIFY_SMALL_MEM -DWOLFSSL_MLKEM_SMALL_MEMORY'
make -j4
cd ../..
cc -std=c99 -Wall -Wextra -Werror -I .deps/wolfssl \
  ci/cheerlightsq_host.c firmware/cheerlightsq/protocol.c \
  .deps/wolfssl/src/.libs/libwolfssl.a -lpthread -lm -o /tmp/cheerlightsq-host
timeout 35 /tmp/cheerlightsq-host site/cheerlights/lab-ca.pem
# The following must fail at the TLS handshake, with the errors above:
timeout 35 /tmp/cheerlightsq-host site/cheerlights/lab-ca.pem wrong-name.invalid
timeout 35 /tmp/cheerlightsq-host -
```

Initial configuration `--enable-mlkem=768` enabled no ML-KEM operations;
corrected to `768,make,dec`. This pin leaves two unused static TLS helpers when
ECC is disabled; the native experiment keeps those warnings visible rather
than treating unused-function warnings as errors. No verification bypass or
library-source patch was used. This native configuration is not a validated
MCU configuration.

## Superseded wolfSSL distribution question

The pinned wolfSSL `LICENSING` supplies GPLv3 for this use; the narrow GPLv2
exception list does not include this firmware. A commercial option is offered.
Original MIT project contributions can remain MIT, but that does not make the
linked wolfSSL firmware MIT-only or settle corresponding-source obligations.

ESP-IDF5.4.3 pins `components/esp_wifi/lib` to
`eda58fb15f0cdd4cb8bac2b46ea97b31f0ef0316`. Its `README.rst` explicitly says
these are binary Wi-Fi libraries under Apache2.0; `esp32/` contains `.a`
archives, not their preferred source. Apache2.0 itself is not the incompatibility
claim: complete corresponding source/system-library exception coverage for a
combined GPLv3 image has not been established. No commercial licence is assumed.

Alex answered that Dynamic Devices has no commercial wolfSSL licence and then
selected the official Espressif `esp-pqc` route. Do not reopen this question or
require a commercial licence for the new Apache/MIT stack. Check its actual
transitive notices/corresponding sources and security status before publication.
Do not publish an image merely because compilation or host TLS succeeds.

The existing ESP8266 probe targets HTTPS8091 with hybrid key exchange and
classical certificate authentication. It is not a strict-PQC CheerLights client
and its image is not distribution-eligible. Do not silently downgrade the new
client to that profile. Memory and SDK/wolfSSL redistribution obligations are
open gates, especially on ESP8266.

Proposed reusable inputs: ESP-IDF5.4.3 commit
`ea1c174c1cbb7348bd8ba0ff1eb306246938dd80` for ESP32; existing pinned
ESP8266 RTOS SDK `89a3f254b63819035f65d9c5dcdae8864f1a6a8a`; wolfSSL
`3c5eead44904df64e6a5a1f4ebdce377d35a849a`. Firmware cross-builds run only
on the admitted DD runner139/group1. Host-library interoperability checks do
not establish MCU feasibility. No live-server administration or ACL changes.

Assisted-by: Briar
