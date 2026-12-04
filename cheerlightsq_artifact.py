# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Assemble an explicit ESP-IDF image candidate, never a Zephyr-shaped artifact.

Packaging is not licence clearance, hardware acceptance or publication authority.
The caller supplies reviewed distribution notices; no ambient files or secrets
are collected. This module neither cross-compiles nor writes to a device.
"""
import io
import json
from pathlib import Path
import zipfile

import firmware_inventory as inventory


OUTPUTS = {"bootloader.bin": "bootloader/bootloader.bin",
           "partition-table.bin": "partition_table/partition-table.bin",
           "firmware.bin": "cheerlightsq_client.bin",
           "firmware.elf": "cheerlightsq_client.elf",
           "firmware.map": "cheerlightsq_client.map"}
NOTICES = ("LICENSE", "THIRD_PARTY.md", "ESP-IDF-LICENSE", "ESP-PQC-LICENSE",
           "MBEDTLS-LICENSE", "TFPSA-LICENSE", "LIBOQS-LICENSE", "CJSON-LICENSE")


def build_file(build, relative):
    if Path(build).is_symlink():
        raise ValueError("Symlink in image output path")
    root = Path(build).resolve(strict=True)
    candidate = root / relative
    # Refuse symlinked parents as well as symlinked leaves.
    if any(path.is_symlink() for path in (candidate, *candidate.parents) if path != root.parent):
        raise ValueError("Symlink in image output path")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError("Image output is outside the exact build")
    raw = resolved.read_bytes()
    if not raw:
        raise ValueError("Empty image output")
    return raw


def assemble(build, config, report, notices, *, now=None):
    """Return a self-contained candidate ZIP and manifest, with no public writes.

    Only the named build outputs/config/notices enter the archive. Every image
    must match the compile report. Candidate status remains explicitly false
    for distribution until the publishing workflow has checked its own gates.
    """
    from ci import cheerlightsq_client as pins
    if (report.get("kind") != "compile-only-feasibility" or report.get("target") != "esp32" or
            report.get("flash_bytes") != 4194304 or
            report.get("security_preparation", {}).get("tree") != pins.esp_pqc_security.FIXED_TREE):
        raise ValueError("Unaccepted build or maintained source identity")
    for key, value in (("sdk_commit", pins.IDF), ("esp_pqc_commit", pins.PQC),
                       ("mbedtls_commit", pins.MBEDTLS), ("liboqs_commit", pins.LIBOQS),
                       ("cjson_commit", pins.CJSON), ("container", pins.IMAGE)):
        if report.get(key) != value:
            raise ValueError("Unexpected pinned build input: " + key)
    head = report.get("source_commit", "")
    if len(head) != 40 or any(c not in "0123456789abcdef" for c in head):
        raise ValueError("Invalid exact source revision")
    files = {name: build_file(build, relative) for name, relative in OUTPUTS.items()}
    if not isinstance(config, bytes) or inventory.digest(config) != report.get("sdkconfig_sha256"):
        raise ValueError("Compiled sdkconfig checksum mismatch")
    lines = config.decode("utf-8").splitlines()
    if any(line not in lines for line in ("CONFIG_MBEDTLS_USE_BUNDLED_PQC=y",
            "CONFIG_MBEDTLS_SSL_PROTO_TLS1_3=y",
            "CONFIG_MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_GROUP_X25519MLKEM768=y",
            "CONFIG_MBEDTLS_SSL_TLS1_3_SIG_MLDSA65=y")) or "CONFIG_MBEDTLS_SSL_PROTO_TLS1_2=y" in lines:
        raise ValueError("Compiled configuration is not the strict PQC client")
    files["sdkconfig"] = config
    for name in NOTICES:
        raw = notices.get(name)
        if not isinstance(raw, bytes) or not raw.strip():
            raise ValueError("Missing distribution notice: " + name)
        files[name] = raw
    parts = report.get("parts")
    if not isinstance(parts, list) or len(parts) != 3:
        raise ValueError("Incomplete compile-report layout")
    normalized = []
    for part, name, offset in zip(parts, tuple(OUTPUTS)[:3], (0x1000, 0x8000, 0x10000)):
        if (part.get("file") != OUTPUTS[name] or part.get("offset") != offset or
                part.get("bytes") != len(files[name]) or part.get("sha256") != inventory.digest(files[name])):
            raise ValueError("Compile-report segment mismatch: " + name)
        normalized.append(dict(part, file=name))
    manifest = {"schema": 1, "board": "esp32-wroom-32", "chip": "esp32", "profile": "cheerlightsq",
                "source_head": head, "flash_bytes": 4194304, "flash_layout": "esp-idf-esp32-v1",
                "boot_method": "ESP-IDF unsigned development image", "parts": normalized,
                "sdk_revision": pins.IDF, "sdk_version": "ESP-IDF6.0.3", "build_image": pins.IMAGE,
                "esp_pqc_revision": pins.PQC, "mbedtls_revision": pins.esp_pqc_security.MBED_FIXED,
                "tfpsa_revision": pins.esp_pqc_security.CRYPTO_FIXED,
                "maintenance_tree": pins.esp_pqc_security.FIXED_TREE, "liboqs_revision": pins.LIBOQS,
                "cjson_revision": pins.CJSON, "hardware_tested": False, "pqc_tls": False,
                "distribution_eligible": False, "experimental_candidate": True,
                "sha256": {name: inventory.digest(raw) for name, raw in files.items()}}
    files.update(inventory.make_documents(manifest, now))
    manifest["sha256"].update({name: inventory.digest(files[name]) for name in inventory.INVENTORIES})
    inventory.validate_documents(files, manifest)
    files["manifest.json"] = inventory.encoded(manifest)
    files["SHA256SUMS"] = "".join(f"{inventory.digest(raw)}  {name}\n" for name, raw in sorted(files.items())).encode()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for name, raw in sorted(files.items()):
            output.writestr(zipfile.ZipInfo("cheerlightsq/" + name, (1980, 1, 1, 0, 0, 0)),
                            raw, compress_type=zipfile.ZIP_DEFLATED)
    return archive.getvalue(), manifest
