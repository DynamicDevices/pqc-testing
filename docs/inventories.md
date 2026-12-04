# Review the software and cryptography inventories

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
