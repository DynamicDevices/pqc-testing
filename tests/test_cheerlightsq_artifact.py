# SPDX-License-Identifier: MIT. Assisted-by: Briar.
import copy
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock
import zipfile

import cheerlightsq_artifact as artifact
from ci import cheerlightsq_client as pins
import firmware_inventory as inventory
import firmware_site as site


def partition_table(entries=None):
    entries = entries or ((1, 2, 0x9000, 0x6000, b'nvs', 0),
                          (1, 1, 0xf000, 0x1000, b'phy_init', 0),
                          (0, 0, 0x10000, 0x300000, b'factory', 0))
    raw = b''.join(struct.pack('<2sBBLL16sL', b'\xaa\x50', *entry) for entry in entries)
    raw += b'\xeb\xeb' + b'\xff' * 14 + hashlib.md5(raw).digest()
    return raw + b'\xff' * (0xc00 - len(raw))


class CheerLightsArtifactTests(unittest.TestCase):
    def s2_fixture(self, build):
        config, report, notices = self.fixture(build)
        config = config.replace(b'CONFIG_IDF_TARGET="esp32"', b'CONFIG_IDF_TARGET="esp32s2"')
        config += (b'CONFIG_ESP_CONSOLE_USB_CDC=y\nCONFIG_ESP_CONSOLE_USB_CDC_RX_BUF_SIZE=1024\n'
                   b'CONFIG_CHEERLIGHTSQ_LED_GPIO=33\nCONFIG_CHEERLIGHTSQ_LED_COUNT=1\n'
                   b'CONFIG_CHEERLIGHTSQ_LED_BRIGHTNESS=16\n')
        report['target'] = 'esp32s2'
        report['sdkconfig_sha256'] = inventory.digest(config)
        path = build / artifact.OUTPUTS['firmware.map']
        path.write_bytes(path.read_bytes().replace(b'/esp32/no-rtti/', b'/esp32s2/no-rtti/'))
        for name in ('bootloader.bin', 'firmware.bin'):
            path = build / artifact.OUTPUTS[name]
            header = bytearray(32)
            header[0] = 0xe9
            header[12] = 2  # esptool ESP32-S2 image chip ID
            path.write_bytes(header)
        for part in report['parts']:
            content = (build / part['file']).read_bytes()
            part.update(bytes=len(content), sha256=inventory.digest(content))
        target = dict(self.target, id='esp32s2mini-cheerlightsq', board='esp32s2_lolin_mini',
                      family='ESP32-S2', chip='esp32s2', flash_layout='esp-idf-esp32s2-v1')
        return config, report, notices, target

    def test_s2_distribution_roundtrip_is_chip_usb_led_and_runtime_bound(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices, target = self.s2_fixture(build)
            raw, manifest = artifact.assemble(build, config, report, notices, distribution=True)
            files, size = artifact.read_archive(raw, target, 'a' * 40)
            self.assertEqual(size, 4194304)
            self.assertEqual(manifest['led'], {'gpio': 33, 'count': 1, 'order': 'GRB', 'brightness': 16})
            self.assertEqual(manifest['console'], 'USB CDC ACM')
            self.assertFalse(manifest['psram_enabled'])
            self.assertEqual(manifest['distribution_review']['runtime'], 'picolibc-esp32s2-no-rtti')
            self.assertEqual(files['sdkconfig'], config)
            with self.assertRaisesRegex(ValueError, 'identity mismatch'):
                artifact.read_archive(raw, self.target, 'a' * 40)
            provenance = json.loads(files['provenance.json'])
            self.assertEqual(provenance['build']['led'], manifest['led'])

    def test_s2_refuses_wrong_console_gpio_count_brightness_and_psram(self):
        with tempfile.TemporaryDirectory() as temporary:
            config, _, _, _ = self.s2_fixture(Path(temporary))
            for old, new in ((b'USB_CDC=y', b'USB_CDC=n'), (b'RX_BUF_SIZE=1024', b'RX_BUF_SIZE=64'),
                             (b'LED_GPIO=33', b'LED_GPIO=4'), (b'LED_COUNT=1', b'LED_COUNT=7'),
                             (b'LED_BRIGHTNESS=16', b'LED_BRIGHTNESS=255')):
                with self.subTest(old=old), self.assertRaises(ValueError):
                    artifact.check_configuration(config.replace(old, new), 'esp32s2')
            with self.assertRaisesRegex(ValueError, 'external-RAM'):
                artifact.check_configuration(config + b'CONFIG_SPIRAM=y\n', 'esp32s2')
            with self.assertRaises(ValueError):
                artifact.check_configuration(config, 'esp32')
            for flag in ('CONFIG_ESP_CONSOLE_UART_DEFAULT', 'CONFIG_ESP_CONSOLE_UART_CUSTOM',
                         'CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG', 'CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG'):
                with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, 'native USB console only'):
                    artifact.check_configuration(config + (flag + '=y\n').encode(), 'esp32s2')

    def test_s2_refuses_cross_chip_executable_and_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices, _ = self.s2_fixture(build)
            path = build / artifact.OUTPUTS['bootloader.bin']
            path.write_bytes(bytes(32))
            report['parts'][0]['sha256'] = inventory.digest(path.read_bytes())
            with self.assertRaisesRegex(ValueError, 'executable image'):
                artifact.assemble(build, config, report, notices, distribution=True)
            config, report, notices, _ = self.s2_fixture(build)
            path = build / artifact.OUTPUTS['firmware.map']
            path.write_bytes(path.read_bytes().replace(b'/esp32s2/no-rtti/', b'/esp32/no-rtti/'))
            with self.assertRaisesRegex(ValueError, 'runtime linkage'):
                artifact.assemble(build, config, report, notices, distribution=True)

    def setUp(self):
        # Only synthetic fixtures use a synthetic reviewed corpus identity.
        patcher = mock.patch.object(artifact, 'REVIEWED_NOTICE_BUNDLE',
                                    inventory.digest(b"synthetic-notice: packaging test, not legal clearance"))
        patcher.start()
        self.addCleanup(patcher.stop)

    target = {"id": "esp32-cheerlightsq", "board": "esp32-wroom-32", "family": "ESP32",
              "profile": "cheerlightsq", "offset": 0x1000, "flash_layout": "esp-idf-esp32-v1"}

    def published_fixture(self, raw, mutate=None):
        # Synthetic publisher contract only, using the test-only corpus above.
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        manifest = json.loads(files["cheerlightsq/manifest.json"])
        manifest["distribution_eligible"] = True
        manifest["distribution_review"] = artifact.distribution_clearance(
            {name.removeprefix('cheerlightsq/'): value for name, value in files.items()})
        now = json.loads(files['cheerlightsq/provenance.json'])['created']
        for name, value in inventory.make_documents(manifest, now).items():
            files['cheerlightsq/' + name] = value
            manifest['sha256'][name] = inventory.digest(value)
        files["cheerlightsq/manifest.json"] = inventory.encoded(manifest)
        if mutate:
            mutate(files)
        files["cheerlightsq/SHA256SUMS"] = "".join(
            f"{inventory.digest(content)}  {name.removeprefix('cheerlightsq/')}\n"
            for name, content in sorted(files.items()) if name != "cheerlightsq/SHA256SUMS").encode()
        result = io.BytesIO()
        with zipfile.ZipFile(result, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        return result.getvalue()

    def fixture(self, build):
        for name, relative in artifact.OUTPUTS.items():
            path = build / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(("synthetic " + name).encode())
        (build / artifact.OUTPUTS['partition-table.bin']).write_bytes(partition_table())
        runtime = '/opt/esp/tools/xtensa-esp-elf/esp-15.2.0_20251204/picolibc/lib/esp32/no-rtti/'
        (build / artifact.OUTPUTS['firmware.map']).write_text(
            ''.join('LOAD ' + runtime + name + '\n' for name in ('libc.a', 'libm.a', 'libgcc.a')))
        (build / 'compile_commands.json').write_text(json.dumps([
            {'file': '/work/main.c', 'command': 'xtensa-esp-elf-gcc -c /work/main.c'}]))
        config = ('CONFIG_IDF_TARGET="esp32"\nCONFIG_ESPTOOLPY_FLASHSIZE_4MB=y\n'
                  "CONFIG_LIBC_PICOLIBC=y\nCONFIG_MBEDTLS_USE_BUNDLED_PQC=y\nCONFIG_MBEDTLS_SSL_PROTO_TLS1_3=y\n"
                  "CONFIG_MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_GROUP_X25519MLKEM768=y\n"
                  "CONFIG_MBEDTLS_SSL_TLS1_3_SIG_MLDSA65=y\n").encode()
        report = {"kind": "compile-only-feasibility", "target": "esp32", "flash_bytes": 4194304,
                  "security_preparation": {"tree": pins.esp_pqc_security.FIXED_TREE}, "source_commit": "a" * 40,
                  "sdk_commit": pins.IDF, "esp_pqc_commit": pins.PQC, "mbedtls_commit": pins.MBEDTLS,
                  "liboqs_commit": pins.LIBOQS, "cjson_commit": pins.CJSON, "container": pins.IMAGE,
                  "tls13_kconfig_sha256": pins.KCONFIG_TLS13,
                  "sdkconfig_sha256": inventory.digest(config)}
        report["parts"] = [{"file": relative, "offset": offset, "bytes": (build / relative).stat().st_size,
                            "sha256": inventory.digest((build / relative).read_bytes())}
                           for relative, offset in zip(list(artifact.OUTPUTS.values())[:3], (0x1000, 0x8000, 0x10000))]
        notices = {name: b"synthetic-notice: packaging test, not legal clearance" for name in artifact.NOTICES}
        return config, report, notices

    def test_explicit_distribution_requires_reviewed_exact_runtime_notices(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices = self.fixture(build)
            raw, manifest = artifact.assemble(build, config, report, notices, distribution=True)
            self.assertTrue(manifest['distribution_eligible'])
            files, size = artifact.read_archive(raw, self.target, 'a' * 40)
            self.assertEqual(size, 4194304)
            self.assertIn('sbom.spdx.json', files)
            self.assertIn('cbom.cdx.json', files)
            provenance = json.loads(files['provenance.json'])
            self.assertEqual(provenance['build']['distribution_review'], manifest['distribution_review'])
            sbom = json.loads(files['sbom.spdx.json'])
            self.assertTrue(any('picolibc' in p['name'] for p in sbom['packages']))
            self.assertTrue(any('GCC runtime' in p['name'] for p in sbom['packages']))
            notices['DEPENDENCY-NOTICES.zip'] += b'changed corpus'
            with self.assertRaisesRegex(ValueError, 'reviewed corpus'):
                artifact.assemble(build, config, report, notices, distribution=True)

    def test_distribution_review_rejects_runtime_plugin_and_test_source_drift(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices = self.fixture(build)
            files = {name: (build / path).read_bytes() for name, path in artifact.OUTPUTS.items()}
            files.update(notices)
            files['sdkconfig'] = config
            mutations = ({'sdkconfig': config.replace(b'CONFIG_LIBC_PICOLIBC=y', b'CONFIG_LIBC_NEWLIB=y')},
                         {'firmware.map': files['firmware.map'].replace(b'/picolibc/', b'/unknown/')},
                         {'compile_commands.json': b'[{"file":"/work/main.c","command":"gcc -fplugin=unknown"}]'},
                         {'compile_commands.json': b'[{"file":"/work/test/copyleft.c","command":"gcc"}]'})
            for mutation in mutations:
                with self.assertRaises(ValueError):
                    artifact.distribution_clearance(dict(files, **mutation))

    def test_partition_table_rejects_mismatched_layout_corruption_and_app_bounds(self):
        valid = partition_table()
        artifact.check_partition_table(valid, 883840)
        for raw, size in ((valid[:-1], 20), (valid, 0), (valid, 0x300001),
                          (valid[:112] + b'\x00' * 16 + valid[128:], 20),
                          (valid[:-1] + b'\x00', 20)):
            with self.assertRaises(ValueError):
                artifact.check_partition_table(raw, size)
        # Recomputed MD5 must not make an unsafe but internally consistent table valid.
        for app_entry in ((0, 0, 0x20000, 0x300000, b'factory', 0),
                          (0, 0, 0x10000, 0x310000, b'factory', 0),
                          (0, 0, 0x10000, 0x300000, b'factory', 1)):
            raw = partition_table(((1, 2, 0x9000, 0x6000, b'nvs', 0),
                                   (1, 1, 0xf000, 0x1000, b'phy_init', 0), app_entry))
            with self.assertRaisesRegex(ValueError, 'fixed development layout'):
                artifact.check_partition_table(raw, 20)

    def test_candidate_rejects_wrong_partition_even_with_matching_report_hash(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices = self.fixture(build)
            raw = partition_table(((1, 2, 0x9000, 0x6000, b'nvs', 0),
                                   (1, 1, 0xf000, 0x1000, b'phy_init', 0),
                                   (0, 0, 0x20000, 0x300000, b'factory', 0)))
            (build / artifact.OUTPUTS['partition-table.bin']).write_bytes(raw)
            report['parts'][1]['sha256'] = inventory.digest(raw)
            with self.assertRaisesRegex(ValueError, 'fixed development layout'):
                artifact.assemble(build, config, report, notices)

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

    def test_device_provisioning_and_unsupported_ram_configs_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            config, report, notices = self.fixture(build)
            for setting in ("CONFIG_SECURE_BOOT=y", "CONFIG_SECURE_BOOT_V1_ENABLED=y",
                            "CONFIG_SECURE_BOOT_V2_ENABLED=y", "CONFIG_SECURE_BOOT_V2_RSA_ENABLED=y",
                            "CONFIG_SECURE_BOOT_FUTURE_SUPPORTED=y", "CONFIG_SECURE_FLASH_ENC_ENABLED=y",
                            "CONFIG_SPIRAM=y"):
                changed = config + (setting + "\n").encode()
                report["sdkconfig_sha256"] = inventory.digest(changed)
                with self.assertRaisesRegex(ValueError, "Provisioning"):
                    artifact.assemble(build, changed, report, notices)

    def test_sdk_capability_metadata_is_not_provisioning(self):
        with tempfile.TemporaryDirectory() as temporary:
            config, _, _ = self.fixture(Path(temporary))
            metadata = ("CONFIG_SECURE_BOOT_V1_SUPPORTED=y\nCONFIG_SECURE_BOOT_V2_RSA_SUPPORTED=y\n"
                        "CONFIG_SECURE_BOOT_V2_ECC_SUPPORTED=y\nCONFIG_SECURE_BOOT_V2_PREFERRED=y\n").encode()
            artifact.check_configuration(config + metadata)
            with self.assertRaisesRegex(ValueError, 'CONFIG_SECURE_BOOT'):
                artifact.check_configuration(config + metadata + b'CONFIG_SECURE_BOOT=y\n')

    def test_notice_collection_only_reads_named_roots_and_never_follows_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dep = root / "dependency"
            dep.mkdir()
            (dep / "LICENSE").write_bytes(b"synthetic licence")
            (dep / "private-wifi.txt").write_bytes(b"synthetic private data excluded")
            (dep / ".git").mkdir()
            (dep / ".git/NOTICE").write_bytes(b"git-internal fixture excluded")
            outside = root / "NOTICE-outside"
            outside.write_bytes(b"outside fixture excluded")
            (dep / "NOTICE-link").symlink_to(outside)
            bundle, records = artifact.collect_notices({"Fixture": dep})
            with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
                self.assertEqual(archive.namelist(), ["Fixture/LICENSE"])
                self.assertEqual(archive.read("Fixture/LICENSE"), b"synthetic licence")
            self.assertEqual(records, [{"path": "Fixture/LICENSE", "bytes": 17,
                                       "sha256": inventory.digest(b"synthetic licence")}])
            with self.assertRaises(ValueError):
                artifact.collect_notices({"../escape": dep})
            with self.assertRaises(ValueError):
                artifact.collect_notices({"Empty": root / "missing"})

    def test_actions_staging_preserves_exact_profile_directory_without_nested_candidate(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build = root / 'build'
            build.mkdir()
            config, report, notices = self.fixture(build)
            raw, _ = artifact.assemble(build, config, report, notices)
            cleared_fixture = self.published_fixture(raw)
            destination = root / 'upload'
            self.assertEqual(artifact.stage_distribution(cleared_fixture, destination,
                                                        self.target, 'a' * 40), destination)
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, 'w') as archive:
                for path in sorted(destination.rglob('*')):
                    if path.is_file():
                        archive.write(path, path.relative_to(destination).as_posix())
            files, size = artifact.read_archive(stream.getvalue(), self.target, 'a' * 40)
            self.assertEqual(size, 4194304)
            self.assertEqual(files['firmware.bin'], (build / artifact.OUTPUTS['firmware.bin']).read_bytes())
            self.assertFalse((destination / 'client-candidate.zip').exists())

    def test_staging_refuses_uncleared_wrong_source_and_existing_paths_before_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build = root / 'build'
            build.mkdir()
            config, report, notices = self.fixture(build)
            raw, _ = artifact.assemble(build, config, report, notices)
            destination = root / 'upload'
            with self.assertRaisesRegex(ValueError, 'clearance'):
                artifact.stage_distribution(raw, destination, self.target, 'a' * 40)
            self.assertFalse(destination.exists())
            cleared_fixture = self.published_fixture(raw)
            with self.assertRaisesRegex(ValueError, 'identity mismatch'):
                artifact.stage_distribution(cleared_fixture, destination, self.target, 'b' * 40)
            self.assertFalse(destination.exists())
            destination.mkdir()
            sentinel = destination / 'unrelated.txt'
            sentinel.write_bytes(b'preserve')
            with self.assertRaises(FileExistsError):
                artifact.stage_distribution(cleared_fixture, destination, self.target, 'a' * 40)
            self.assertEqual(list(destination.iterdir()), [sentinel])
            self.assertEqual(sentinel.read_bytes(), b'preserve')
            linked = root / 'linked'
            linked.symlink_to(destination, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'Symlink'):
                artifact.stage_distribution(cleared_fixture, linked / 'nested', self.target, 'a' * 40)
            self.assertFalse((destination / 'nested').exists())

    def test_publisher_refuses_uncleared_candidate(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            args = self.fixture(build)
            raw, _ = artifact.assemble(build, *args)
            with self.assertRaisesRegex(ValueError, "distribution clearance"):
                site.image_from_archive(raw, self.target, "a" * 40)

    def test_publisher_preserves_full_layout_and_idf_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            args = self.fixture(build)
            raw, _ = artifact.assemble(build, *args)
            raw = self.published_fixture(raw)
            files, size = site.image_from_archive(raw, self.target, "a" * 40)
            self.assertEqual(size, 4194304)
            self.assertEqual(files["evidence.zip"], raw)
            self.assertIn("sdkconfig", files)
            self.assertNotIn("zephyr.config", files)
            self.assertEqual([p["offset"] for p in json.loads(files["build-manifest.json"])["parts"]],
                             [0x1000, 0x8000, 0x10000])
            for part in ("bootloader.bin", "partition-table.bin", "firmware.bin"):
                self.assertIn(part, files)

    def test_publisher_rejects_wrong_source_corruption_traversal_or_missing_notice(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            args = self.fixture(build)
            raw, _ = artifact.assemble(build, *args)
            with self.assertRaisesRegex(ValueError, "identity"):
                site.image_from_archive(self.published_fixture(raw), self.target, "b" * 40)
            for mutate in (lambda f: f.update({"cheerlightsq/bootloader.bin": b"tampered"}),
                           lambda f: f.update({"../outside": b"unexpected"}),
                           lambda f: f.pop("cheerlightsq/CJSON-LICENSE")):
                with self.assertRaises(ValueError):
                    site.image_from_archive(self.published_fixture(raw, mutate), self.target, "a" * 40)

    def test_catalogue_exposes_all_segments_only_after_clearance(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            args = self.fixture(build)
            raw, _ = artifact.assemble(build, *args)
            run = {"id": 7, "head_sha": "a" * 40, "run_attempt": 1,
                   "workflow_id": 8, "html_url": "https://github.com/DynamicDevices/pqc-testing/actions/runs/7"}
            target = dict(self.target, artifact_board="esp32", channel="cheerlightsq")
            policy = {"targets": [target], "channels": {"cheerlightsq": {}}}
            api = mock.Mock()
            api.json.return_value = {"artifacts": [{"id": 9, "name": "pqc-esp32-" + "a" * 40}]}
            for eligible in (False, True):
                api.archive.return_value = self.published_fixture(raw) if eligible else raw
                output = build / str(eligible)
                output.mkdir()
                with mock.patch.object(site, "latest", return_value=run):
                    result = site.catalogue(api, policy, output)
                entry = result["builds"][0]
                self.assertEqual(entry["available"], eligible)
                if eligible:
                    self.assertTrue(entry["config"].endswith("/sdkconfig"))
                    self.assertEqual([p["offset"] for p in entry["parts"]], [0x1000, 0x8000, 0x10000])
                    self.assertFalse(entry["pqc_tls"])
                    self.assertFalse(entry["hardware_tested"])
                else:
                    self.assertIn("distribution clearance", entry["reason"])
