# SPDX-License-Identifier: MIT. Assisted-by: Briar.
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import cheerlightsq_artifact as artifact
from ci import cheerlightsq_client as pins
import firmware_inventory as inventory


class CheerLightsArtifactTests(unittest.TestCase):
    def fixture(self, build):
        for name, relative in artifact.OUTPUTS.items():
            path = build / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(("synthetic " + name).encode())
        config = ("CONFIG_MBEDTLS_USE_BUNDLED_PQC=y\nCONFIG_MBEDTLS_SSL_PROTO_TLS1_3=y\n"
                  "CONFIG_MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_GROUP_X25519MLKEM768=y\n"
                  "CONFIG_MBEDTLS_SSL_TLS1_3_SIG_MLDSA65=y\n").encode()
        report = {"kind": "compile-only-feasibility", "target": "esp32", "flash_bytes": 4194304,
                  "security_preparation": {"tree": pins.esp_pqc_security.FIXED_TREE}, "source_commit": "a" * 40,
                  "sdk_commit": pins.IDF, "esp_pqc_commit": pins.PQC, "mbedtls_commit": pins.MBEDTLS,
                  "liboqs_commit": pins.LIBOQS, "cjson_commit": pins.CJSON, "container": pins.IMAGE,
                  "sdkconfig_sha256": inventory.digest(config)}
        report["parts"] = [{"file": relative, "offset": offset, "bytes": (build / relative).stat().st_size,
                            "sha256": inventory.digest((build / relative).read_bytes())}
                           for relative, offset in zip(list(artifact.OUTPUTS.values())[:3], (0x1000, 0x8000, 0x10000))]
        notices = {name: b"synthetic-notice: packaging test, not legal clearance" for name in artifact.NOTICES}
        return config, report, notices

    def test_exact_self_contained_candidate_without_ambient_files_or_acceptance_claim(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices = self.fixture(build)
            (build / "private-wifi.txt").write_bytes(b"not a real credential; must not be copied")
            raw, manifest = artifact.assemble(build, config, report, notices)
            self.assertFalse(manifest["distribution_eligible"])
            self.assertFalse(manifest["hardware_tested"])
            self.assertFalse(manifest["pqc_tls"])
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                self.assertNotIn("cheerlightsq/private-wifi.txt", archive.namelist())
                files = {name.removeprefix("cheerlightsq/"): archive.read(name) for name in archive.namelist()}
                self.assertEqual(json.loads(files["manifest.json"]), manifest)
                inventory.validate_documents(files, manifest)
                for name, digest in manifest["sha256"].items():
                    self.assertEqual(inventory.digest(files[name]), digest)

    def test_rejects_changed_pin_report_image_config_or_missing_notice(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices = self.fixture(build)
            for change in (lambda r: r.update(sdk_commit="0" * 40),
                           lambda r: r["parts"][1].update(offset=0x9000),
                           lambda r: r["parts"][0].update(sha256="0" * 64),
                           lambda r: r.update(parts=[])):
                changed = copy.deepcopy(report)
                change(changed)
                with self.assertRaises(ValueError):
                    artifact.assemble(build, config, changed, notices)
            with self.assertRaises(ValueError):
                artifact.assemble(build, config + b"changed", report, notices)
            incomplete = dict(notices)
            del incomplete[artifact.NOTICES[-1]]
            with self.assertRaises(ValueError):
                artifact.assemble(build, config, report, incomplete)

    def test_symlink_output_refused_even_when_pointing_inside_build(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices = self.fixture(build)
            app = build / artifact.OUTPUTS["firmware.bin"]
            app.rename(build / "other.bin")
            app.symlink_to(build / "other.bin")
            with self.assertRaisesRegex(ValueError, "Symlink"):
                artifact.assemble(build, config, report, notices)
