# Review the software and cryptography inventories

## Firmware: follow the exact image, not the latest source tree

Each available ESP32/S3/C3 board/profile in the browser installer links to:

- `sbom.spdx.json`: SPDX 2.3 firmware digest, curated source revisions, SDK and
  build-container identity, output/configuration hashes and licence notices.
- `cbom.cdx.json`: CycloneDX 1.6 reviewed application crypto and implementation
  dependencies. The baseline has no claimed application PQC algorithms;
  `mldsa44` records ML-DSA-44 and its SHAKE128/SHAKE256 dependencies as configured
  source inputs, not hardware-observed operations.
- `provenance.json`: exact board/profile, source, modules, toolchain/container,
  flash offset, binary/configuration digests and pinned schema identities.
- `claims.json`: expected serial controls, separately empty observed controls,
  and explicit boot-chain, hardware, PQC-TLS and security limits.
- `evidence.zip`: the original image, ELF/map, configuration, notices, public
  fixture where applicable, all inventories, manifest and `SHA256SUMS`.

The ZIP is content-addressed: its URL contains run ID, attempt, board/profile and
the ZIP's SHA-256, also recorded in `firmware/catalog.json`. Different attempts or
contents cannot silently replace the same evidence URL. After downloading, check
the ZIP against that catalogue digest, extract it, and run `sha256sum -c SHA256SUMS`.
Save the bundle and its expected digest with your experiment: Actions artifacts
expire after 14 days, and future Pages deployments need not retain older bundles.
These are versioned, downloadable snapshots, not a permanent archive or signed
software attestations. HTTPS and the repository/build controls remain the trust
boundary; a checksum alone does not authenticate a publisher.

The generator is `firmware_inventory.py`. CI validates the generated documents
against the same pinned official schemas used below, and checks exact image and
configuration identities, component/dependency references and permitted claims.
The firmware build performs this validation offline after schema preparation;
the publisher independently checks inventory hashes and semantic bindings before
offering an image. Pre-inventory or malformed artifacts are unavailable, never
silently paired with newly reconstructed inventories.

To validate a downloaded profile locally with `jsonschema` available:

```sh
python3 firmware_inventory.py --schema-dir /your/schema-cache --fetch-schemas \
  --profile-dir /your/extracted-evidence
```

Use the generator revision named by that bundle's source identity. The schema
download contains no firmware or private data. Source inputs are not a claim that
every file is linked; full linked-library discovery, ROM/hardware crypto, full
toolchain/container packages, vulnerability and licence assessment remain gaps.
`NOASSERTION` must not be interpreted as MIT or licence clearance.

Building an inventory does not run the application. For physical acceptance,
retain separate serial results tied to the exact flashed binary hash and board;
do not change `hardware_tested` in an existing build bundle. The expected signature
tests are not secure boot: the ESP ROM loader runs unsigned ESP Simple Boot.
Neither firmware profile implements PQC TLS, Wi-Fi, MQTT or OTA.

## Coverage of the complete demonstration

The page separates firmware, the recorded Docker validation image, the browser
installer and the live lab. Pinned browser runtime packages/notices are only
partial provenance, not a complete browser/OS SBOM or CBOM. No deployment-bound
live-service/host inventories are published. Live protocol observations do not
fill those gaps. Vulnerability and licence assessments are separate activities.

## Recorded Docker validation image

The Docker pack includes two machine-readable inventories so you can inspect
what we built and which cryptography it uses. They describe the recorded local
validation image, **not** the whole public server, your browser or an ESP board.

## Download and read

Use the [versioned release](https://github.com/DynamicDevices/pqc-testing/releases/tag/andysc-pack-v2-20261204)
for the PDF, complete ZIP, inventories and `SHA256SUMS`.
The same JSON is readable directly in the repository:

| File | What it tells you |
| --- | --- |
| [SPDX 2.3 SBOM](../examples/andysc/boms/sbom.spdx.json) | Installed Debian packages, versions and package identifiers, plus hashes of 22 application files. |
| [CycloneDX 1.6 CBOM](../examples/andysc/boms/cbom.cdx.json) | Cryptographic algorithms, relevant libraries, TLS policy and public certificate metadata. Evidence distinguishes observed, configured and inferred facts. |
| [Acceptance results](../examples/andysc/boms/acceptance.json) | The recorded image passed 25 protocol tests and 10 adapter checks, including negative controls. |
| [Build provenance](../examples/andysc/boms/build-provenance.json) | The exact local image ID, versions, architecture, linkage and application source hashes. |

Start with provenance: its `imageId` must match acceptance's `subjectImageId`.
The source hashes let you check that the tests and inventories refer to the same
application files. An image ID is a local Docker image-config digest, not a
registry manifest digest; we are not distributing a prebuilt registry image.

## What the cryptography means

The strict listeners require TLS 1.3 and **X25519MLKEM768** hybrid key exchange:
classical X25519 combined with post-quantum ML-KEM-768. Authentication uses
**ML-DSA-65** certificates and signatures, not classical ECDSA certificates.
The recorded connection used AES-256-GCM for traffic encryption.
SHA-1 also appears because WebSocket Upgrade requires it; that is not certificate
authentication. PBKDF2-HMAC-SHA512 describes Mosquitto password hashing.

The certificate entries describe a disposable validation CA and leaf. Your own
installation creates fresh ones: do not copy private keys or treat the recorded
certificate as your server's identity.

These are inventories, not a vulnerability scan, licence audit, FIPS certificate
or proof of complete PQC compliance. Package licences marked `NOASSERTION` have
not been individually audited. Host software, browser/CDN dependencies and the
existing Proxmox service are outside the Docker inventory. No private keys or
passwords are included.

## Build your own evidence

Follow the [Docker setup guide](../examples/andysc/README.md) to initialise and
start your own lab. From `examples/andysc/docker`:

```sh
sh docker.sh test
sh docker.sh boms ../my-boms
```

The first command runs real protocol and adapter tests. The second exports
inventories bound to that tested image; mismatched or failed evidence is refused.
Debian base tags and package versions move, so rebuilding later will produce
different versions and hashes. Regenerate after every rebuild.

With Python's `jsonschema` available (`python3-jsonschema` on Debian), validate
your new files from the repository root:

```sh
python3 examples/andysc/review/validate_boms.py --fetch-schemas \
  --bom-dir examples/andysc/my-boms
```

This downloads only pinned official SPDX/CycloneDX schemas and validates locally;
it never uploads your inventories. For offline validation use `--schema-dir`
with the exact schemas described in
[schema-sources.json](../examples/andysc/review/schema-sources.json).
To validate the distributed examples instead, omit `--bom-dir`.
Schema validity proves the JSON structure, not the truth or completeness of an
inventory. Review the [test report](../examples/andysc/TEST-RESULTS.md) for what
was actually exercised and what remains untested.

Assisted-by: Briar.
