"""Synthetic image bindings, negative controls and optional pinned-schema checks."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest

import firmware_inventory as inventory


def fixture(profile="baseline"):
    files = {"zephyr.bin": b"firmware fixture", "zephyr.elf": b"elf fixture", "zephyr.map": b"map fixture",
             "zephyr.config": b"CONFIG_ESP_SIMPLE_BOOT=y\n", "LICENSE": b"MIT"}
    manifest = dict(board="esp32_devkitc/esp32/procpu", chip="esp32", profile=profile, source_head="a"*40,
                    zephyr_revision="b"*40, reference_revision="c"*40 if profile == "mldsa44" else None,
                    modules={"hal_espressif": "d"*40, "hal_xtensa": "e"*40}, sdk_version="1.0.1",
                    build_image="ghcr.io/example@sha256:"+"f"*64,
                    boot_method="ESP_SIMPLE_BOOT; unsigned development image", flash_offset="0x1000",
                    sha256={k: inventory.digest(v) for k, v in files.items()})
    docs = inventory.make_documents(manifest, "2026-12-04T00:00:00Z")
    files.update(docs)
    manifest["sha256"].update({k: inventory.digest(v) for k, v in docs.items()})
    return files, manifest


class FirmwareInventoryTests(unittest.TestCase):
    def test_both_profiles_are_exact_image_bound_with_no_hardware_claim(self):
        for profile in ("baseline", "mldsa44"):
            files, manifest = fixture(profile)
            inventory.validate_documents(files, manifest)
            claims = json.loads(files["claims.json"])
            self.assertFalse(claims["hardware_tested"])
            self.assertFalse(claims["pqc_tls"])
            self.assertFalse(claims["secure_boot"])
            self.assertEqual(claims["observed_controls"], [])
            self.assertEqual(claims["subject"]["image_sha256"], inventory.digest(files["zephyr.bin"]))
            self.assertEqual(claims["source_test"], "src/main.c")
            sbom = json.loads(files["sbom.spdx.json"])
            self.assertFalse(any(f["fileName"] == "./sbom.spdx.json" for f in sbom["files"]))
            self.assertTrue(all(r["spdxElementId"] == "SPDXRef-DOCUMENT"
                                for r in sbom["relationships"] if r["relationshipType"] == "CONTAINS"))

    def test_baseline_does_not_inherit_dilithium_or_pqc_algorithms(self):
        files, _ = fixture()
        cbom = json.loads(files["cbom.cdx.json"])
        self.assertFalse(any(c["type"] == "cryptographic-asset" for c in cbom["components"]))
        self.assertNotIn("software:Dilithium", [c["bom-ref"] for c in cbom["components"]])

    def test_mldsa_records_shake_dependencies_and_expected_negative_controls(self):
        files, _ = fixture("mldsa44")
        cbom = json.loads(files["cbom.cdx.json"])
        self.assertEqual({c["name"] for c in cbom["components"] if c["type"] == "cryptographic-asset"},
                         {"ML-DSA-44", "SHAKE128", "SHAKE256"})
        claims = json.loads(files["claims.json"])
        self.assertIn("reject wrong context", claims["expected_controls"])
        self.assertIn("reject empty signature", claims["expected_controls"])

    def test_mismatched_images_sources_configs_and_claims_are_rejected(self):
        for field in ("source_head", "board", "profile"):
            files, manifest = fixture()
            manifest[field] = "wrong"
            with self.subTest(field=field), self.assertRaises(ValueError):
                inventory.validate_documents(files, manifest)
        for name in ("zephyr.bin", "zephyr.config"):
            files, manifest = fixture()
            files[name] = b"wrong"
            with self.subTest(name=name), self.assertRaises(ValueError):
                inventory.validate_documents(files, manifest)
        files, manifest = fixture()
        claim = json.loads(files["claims.json"])
        claim["hardware_tested"] = True
        files["claims.json"] = inventory.encoded(claim)
        with self.assertRaises(ValueError):
            inventory.validate_documents(files, manifest)

    def test_missing_inventory_and_dangling_or_duplicate_dependencies_rejected(self):
        for mode in ("missing", "dangling", "duplicate", "wrong-version", "missing-source"):
            files, manifest = fixture("mldsa44")
            cbom = json.loads(files["cbom.cdx.json"])
            if mode == "missing":
                del files["cbom.cdx.json"]
            else:
                if mode == "dangling": cbom["dependencies"][0]["dependsOn"].append("absent")
                if mode == "duplicate": cbom["components"].append(copy.deepcopy(cbom["components"][0]))
                if mode == "wrong-version": cbom["components"][0]["version"] = "incorrect"
                if mode == "missing-source": cbom["components"].pop(0)
                files["cbom.cdx.json"] = inventory.encoded(cbom)
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                inventory.validate_documents(files, manifest)

    def test_changed_official_schema_is_refused_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in json.loads(inventory.SCHEMA_INDEX.read_text())["schemas"]:
                (Path(directory) / name).write_text('{}')
            with self.assertRaisesRegex(ValueError, "Pinned official schema differs"):
                inventory.schemas(Path(directory))

    @unittest.skipUnless(os.environ.get("PQC_SCHEMA_DIR"), "Official schemas checked in firmware CI; set PQC_SCHEMA_DIR for host check")
    def test_official_schemas_for_both_profiles(self):
        for profile in ("baseline", "mldsa44"):
            files, _ = fixture(profile)
            inventory.validate_schemas(files, Path(os.environ["PQC_SCHEMA_DIR"]))
