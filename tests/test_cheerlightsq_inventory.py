# SPDX-License-Identifier: MIT. Assisted-by: Briar.
import copy
import json
import os
from pathlib import Path
import unittest

import firmware_inventory as inventory


def fixture():
    files = {name: ("synthetic " + name).encode() for name in (
        "bootloader.bin", "partition-table.bin", "firmware.bin", "firmware.elf", "firmware.map", "sdkconfig")}
    manifest = {"profile": "cheerlightsq", "board": "esp32-wroom-32", "chip": "esp32",
                "source_head": "a" * 40, "flash_bytes": 4194304, "sdk_version": "ESP-IDF6.0.3",
                "build_image": "espressif/idf@sha256:" + "b" * 64,
                "boot_method": "ESP-IDF unsigned development image"}
    manifest["tls13_kconfig_sha256"] = "d" * 64
    for key in ("sdk_revision", "esp_pqc_revision", "mbedtls_revision", "tfpsa_revision",
                "maintenance_tree", "liboqs_revision", "cjson_revision"):
        manifest[key] = "c" * 40
    manifest["sha256"] = {name: inventory.digest(raw) for name, raw in files.items()}
    manifest["parts"] = [{"file": name, "offset": offset, "bytes": len(files[name]),
                          "sha256": manifest["sha256"][name]} for name, offset in (
        ("bootloader.bin", 0x1000), ("partition-table.bin", 0x8000), ("firmware.bin", 0x10000))]
    files.update(inventory.make_documents(manifest, "2026-12-04T00:00:00Z"))
    manifest["sha256"].update({name: inventory.digest(files[name]) for name in inventory.INVENTORIES})
    return files, manifest


class CheerLightsInventoryTests(unittest.TestCase):
    def test_explicit_idf_sources_and_layout_without_hardware_claims(self):
        files, manifest = fixture()
        inventory.validate_documents(files, manifest)
        provenance = json.loads(files["provenance.json"])
        self.assertEqual(provenance["subject"]["layout_sha256"], inventory.digest(inventory.encoded(manifest["parts"])))
        self.assertEqual(provenance["build"]["sdk_revision"], manifest["sdk_revision"])
        self.assertNotIn("zephyr_revision", provenance["build"])
        claims = json.loads(files["claims.json"])
        self.assertFalse(claims["hardware_tested"])
        self.assertFalse(claims["pqc_tls"])
        self.assertEqual(claims["observed_controls"], [])
        sbom = json.loads(files["sbom.spdx.json"])
        names = {package["name"] for package in sbom["packages"]}
        self.assertIn("ESP-IDF", names)
        self.assertNotIn("Zephyr", names)

    def test_each_segment_tampering_invalidates_inventory(self):
        for name in ("bootloader.bin", "partition-table.bin", "firmware.bin"):
            files, manifest = fixture()
            files[name] += b"tampered"
            with self.assertRaises(ValueError):
                inventory.validate_documents(files, manifest)

    def test_changed_layout_or_maintenance_input_is_not_same_evidence(self):
        for field in ("layout", "maintenance_tree", "tfpsa_revision"):
            files, manifest = fixture()
            if field == "layout":
                manifest["parts"][1]["offset"] = 0x9000
            else:
                manifest[field] = "d" * 40
            with self.assertRaises(ValueError):
                inventory.validate_documents(files, manifest)

    def test_missing_part_oversize_or_incorrect_size_rejected(self):
        _, manifest = fixture()
        for change in (lambda m: m["parts"].pop(),
                       lambda m: m["parts"][0].update(bytes=0x7001),
                       lambda m: m.update(flash_bytes=8388608)):
            modified = copy.deepcopy(manifest)
            change(modified)
            with self.assertRaises(ValueError):
                inventory.make_documents(modified)
        files, manifest = fixture()
        manifest["parts"][0]["bytes"] += 1
        files.update(inventory.make_documents(manifest))
        with self.assertRaises(ValueError):
            inventory.validate_documents(files, manifest)

    @unittest.skipUnless(os.environ.get("PQC_SCHEMA_DIR"), "PQC_SCHEMA_DIR not set")
    def test_official_schemas(self):
        files, _ = fixture()
        inventory.validate_schemas(files, Path(os.environ["PQC_SCHEMA_DIR"]))
