# CheerLightsQ experimental ESP32 distribution review

Assisted-by: Briar. Engineering redistribution review, not a certification or
an exhaustive legal/vulnerability audit. Applies only to the pinned source,
container, maintained cryptographic tree and notice corpus enforced by
`cheerlightsq_artifact.py`; changes fail closed pending another review.

## Evidence and selected terms

Admitted runner139 build47453990259, source
`d85ad5d8c33ab921db6f04dad8c418a2b2955c6f`, supplied the actual generated
configuration, linker map, compilation commands and dependency notices.
All466 notice files were checked against report lengths, hashes and member set.
The retained corpus SHA256 is
`3fe69ab22520fc00d21c5802a23f58e0d9f18cc129dfde020ccecd88d446ce4e`.

- Application: repository MIT terms, retained verbatim.
- ESP-IDF and esp-pqc: Apache-2.0. ESP32 Wi-Fi/PHY binary licences match the
  SDK Apache-2.0 text. Retain all bundled third-party notices, not just root
  licences. The image is not represented as an Espressif-endorsed product.
- Maintained Mbed TLS and TF-PSA: select their Apache-2.0 option, not the
  alternative GPL option. Source patches and exact maintained tree are in the
  repository, build manifest and provenance; modified sources are identified.
- cJSON: MIT. liboqs: MIT with upstream exceptions; retain its full notice tree
  and the selected ML-KEM/ML-DSA implementation metadata (MIT OR Apache-2.0 OR
  ISC). Do not apply a root licence to every bundled algorithm by assumption.
- Actual target C runtime: picolibc, selected by generated sdkconfig. Link-map
  libc/libm/libgcc paths resolve through the pinned Espressif
  `esp-15.2.0_20251204` picolibc ESP32/no-rtti sysroot. Preserve its complete
  copyright/permission notices, including BSD/MIT/UCB and other retained terms.
  The picolibc copyright mapping assigns AGPL only to
  `scripts/GeneratePicolibcCrossFile.sh`, and GPL only to test source files;
  neither is compiled into this application. Newlib LGPL clauses describe
  Linux targets, not this selected bare-metal picolibc runtime.
- GCC runtime libraries, including any C++ runtime linkage: GPL with GCC Runtime
  Library Exception3.1. The actual927 compilation units contain no GCC plugin,
  test/helper sources or non-GPL intermediate-code optimizer. The pinned SDK's
  normal GCC compilation of independent application modules qualifies for the
  exception's target-code permission. GCC/build tools themselves are not
  redistributed as this firmware. Their source-scope licences remain in the
  corpus for transparency, not as claims of target linkage.

Keep copyright and attribution texts, disclaimers, source identities and patch
references in every evidence bundle. Do not remove upstream notices or imply
endorsement. This review does not permit shipping a different source tree,
runtime, toolchain plugin, notice corpus or provisioning configuration.

## Enforced output contract

Each new build repeats source/configuration/flash-layout checks and compares its
actual notice corpus, libc selection, runtime map paths and compilation commands
with this reviewed scope. A receipt binds notices, sdkconfig, map and compilation
commands by SHA256; the publisher recomputes that receipt from the exact archive.
The source-pinned container and admitted Actions origin remain independent
requirements; a receipt or a manually flipped eligibility flag is insufficient.

Only main stages expanded `cheerlightsq/` files for the trusted Pages publisher.
SPDX2.3 SBOM, CycloneDX1.6 CBOM, provenance, claims, configuration, compiler/linker
evidence, all three flash segments and notices are required and hash-bound.
The inventories remain curated, not exhaustive ROM/binary vulnerability scans.

The unsigned development image offers no PQC secure-boot or OTA claim. Physical
TLS/colour reception and target peak RAM/stack remain unobserved until separate
exact-image ESP32 serial evidence exists. ESP8266 is unsupported by this stack.
