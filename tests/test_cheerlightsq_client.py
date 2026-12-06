# SPDX-License-Identifier: MIT
"""Builder guard/layout tests, not MCU builds. Assisted-by: Briar."""
import importlib.util
import ast
import json
import os
from pathlib import Path
import tempfile
import shutil
import subprocess
import unittest
import io
import zipfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cheerlightsq_client", ROOT / "ci/cheerlightsq_client.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class ClientBuilderTests(unittest.TestCase):
    def test_only_main_stages_exact_validated_distribution(self):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            (work / 'client-distribution.zip').write_bytes(b'synthetic archive')
            with mock.patch.object(builder.cheerlightsq_artifact, 'stage_distribution') as stage, \
                    mock.patch.object(builder, 'git_head', return_value='a' * 40):
                with mock.patch.dict(os.environ, {'GITHUB_REF': 'refs/heads/briar/cheerlightsq-clients'}):
                    builder.stage_main_distribution(work)
                    stage.assert_not_called()
                with mock.patch.dict(os.environ, {'GITHUB_REF': 'refs/heads/main'}):
                    builder.stage_main_distribution(work)
                    args = stage.call_args.args
                    self.assertEqual(args[0], b'synthetic archive')
                    self.assertEqual(args[1], builder.ROOT / 'build-cheerlightsq-firmware')
                    self.assertEqual(args[2]['id'], 'esp32-cheerlightsq')
                    self.assertEqual(args[3], 'a' * 40)

    def test_build_metadata_is_exact_text_only_and_deterministic(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            link_map = b'/opt/esp/tools/lib/libgcc.a(div.o)\nLOAD /work/build/esp-idf/esp_libc/libesp_libc.a\n'
            (build / 'cheerlightsq_client.map').write_bytes(link_map)
            commands = b'[{"file":"/work/main.c","command":"xtensa-esp-elf-gcc -c /work/main.c"}]'
            (build / 'compile_commands.json').write_bytes(commands)
            (build / 'firmware.bin').write_bytes(b'excluded image')
            (build / 'ambient.txt').write_bytes(b'excluded ambient file')
            config = b'CONFIG_LIBC_PICOLIBC=y\n'
            raw, report = builder.build_metadata(build, config)
            self.assertEqual(raw, builder.build_metadata(build, config)[0])
            self.assertEqual(report['sha256'], builder.hashlib.sha256(raw).hexdigest())
            self.assertEqual(report['archive_references'], ['libesp_libc.a', 'libgcc.a'])
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                self.assertEqual(set(archive.namelist()), {'sdkconfig', 'cheerlightsq_client.map', 'compile_commands.json'})
                self.assertEqual(archive.read('sdkconfig'), config)
                self.assertEqual(archive.read('cheerlightsq_client.map'), link_map)
                self.assertEqual(archive.read('compile_commands.json'), commands)
                for name in archive.namelist():
                    self.assertEqual(report['files'][name], builder.hashlib.sha256(archive.read(name)).hexdigest())
            (build / 'cheerlightsq_client.map').unlink()
            (build / 'cheerlightsq_client.map').symlink_to(build / 'ambient.txt')
            with self.assertRaisesRegex(RuntimeError, 'symlinked'):
                builder.build_metadata(build, config)

    def test_build_metadata_rejects_non_linker_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            (build / 'cheerlightsq_client.map').write_bytes(b'not a link map')
            with self.assertRaisesRegex(RuntimeError, 'no archive'):
                builder.build_metadata(build, b'config')

    def test_build_metadata_rejects_unreviewed_compiler_plugins(self):
        with tempfile.TemporaryDirectory() as temporary:
            build = Path(temporary)
            (build / 'cheerlightsq_client.map').write_bytes(b'LOAD /opt/libgcc.a\n')
            commands = build / 'compile_commands.json'
            for entry in ({'file': '/work/main.c', 'command': 'gcc -fplugin=/unreviewed.so'},
                          {'file': '/work/main.c', 'arguments': ['gcc', '-fplugin=unreviewed']}):
                commands.write_text(json.dumps([entry]))
                with self.assertRaisesRegex(RuntimeError, 'plugin'):
                    builder.build_metadata(build, b'config')
            commands.write_text('[]')
            with self.assertRaisesRegex(RuntimeError, 'Missing compilation'):
                builder.build_metadata(build, b'config')

    def test_partial_report_copy_never_copies_candidate_or_ambient_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            output = work / 'output'
            output.mkdir()
            (work / 'feasibility.json').write_bytes(b'{"distribution_eligible":false}')
            (work / 'client-candidate.zip').write_bytes(b'synthetic image excluded')
            (work / 'private-input.txt').write_bytes(b'synthetic ambient data excluded')
            (work / 'build-metadata.zip').write_bytes(b'synthetic exact build metadata')
            builder.copy_build_reports(work, output)
            self.assertEqual({p.name for p in output.iterdir()}, {'feasibility.json', 'build-metadata.zip'})
            (work / 'dependency-notices.zip').symlink_to(work / 'client-candidate.zip')
            (output / 'feasibility.json').unlink()
            with self.assertRaisesRegex(RuntimeError, 'Symlinked'):
                builder.copy_build_reports(work, output)

    def test_generated_bad_configuration_fails_before_cross_build(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            app = root / 'firmware/cheerlightsq/esp32'
            app.mkdir(parents=True)
            (app / 'sdkconfig').write_bytes(b'invalid generated configuration')
            with mock.patch.object(builder, 'ROOT', root), \
                    mock.patch.object(builder, 'container_guard'), \
                    mock.patch.object(builder, 'verify_dependencies'), \
                    mock.patch.object(builder, 'check_headers'), \
                    mock.patch.object(builder, 'run') as command:
                with self.assertRaisesRegex(ValueError, 'strict PQC'):
                    builder.compile_client()
                self.assertEqual(command.call_count, 1)
                self.assertNotIn('build', command.call_args.args[0])
                argv = command.call_args.args[0]
                self.assertNotIn('set-target', argv)
                self.assertEqual(argv.count('reconfigure'), 1)
                self.assertIn('IDF_TARGET=esp32', argv)
                self.assertEqual(command.call_args.kwargs['timeout'], 300)

    def test_tls13_kconfig_adapter_is_exact_and_keeps_other_options(self):
        source = b'menu "TLS"\n        select MBEDTLS_SSL_PROTO_TLS1_2\n    default y\n'
        fixed = b'menu "TLS"\n    default y\n'
        with mock.patch.object(builder, 'KCONFIG_ORIGINAL', builder.hashlib.sha256(source).hexdigest()), \
                mock.patch.object(builder, 'KCONFIG_TLS13', builder.hashlib.sha256(fixed).hexdigest()):
            self.assertEqual(builder.tls13_kconfig(source), fixed)
            with self.assertRaisesRegex(RuntimeError, 'pinned SDK'):
                builder.tls13_kconfig(source + b'changed')
        with self.assertRaisesRegex(RuntimeError, 'pinned SDK'):
            builder.tls13_kconfig(source)

    def test_tls13_adapter_verification_rejects_modified_wrapper_or_generated_input(self):
        original = b'source "$IDF_PATH/components/mbedtls/Kconfig"\n'
        fixed = b'source "/work/mbedtls-tls13.Kconfig"\n'
        with tempfile.TemporaryDirectory() as temporary:
            dep = Path(temporary)
            wrapper = dep / 'components/mbedtls/Kconfig'
            wrapper.parent.mkdir(parents=True)
            wrapper.write_bytes(fixed)
            generated = dep / 'generated.Kconfig'
            generated.write_bytes(b'fixed content')
            with mock.patch.object(builder, 'TLS13_KCONFIG', generated), \
                    mock.patch.object(builder, 'KCONFIG_TLS13', builder.hashlib.sha256(b'fixed content').hexdigest()), \
                    mock.patch.object(builder.subprocess, 'check_output', return_value=original):
                builder.verify_tls13_kconfig(dep)
                wrapper.write_bytes(fixed + b'changed')
                with self.assertRaisesRegex(RuntimeError, 'Modified'):
                    builder.verify_tls13_kconfig(dep)
                wrapper.write_bytes(fixed)
                generated.write_bytes(b'changed')
                with self.assertRaisesRegex(RuntimeError, 'Modified'):
                    builder.verify_tls13_kconfig(dep)

    def test_embedded_trust_changes_trigger_client_rebuild(self):
        workflow = (ROOT / ".github/workflows/cheerlightsq-client.yml").read_text()
        paths_line = next(line for line in workflow.splitlines()
                          if line.startswith("    paths:"))
        paths = ast.literal_eval(paths_line.split(":", 1)[1].strip())
        self.assertIn("site/cheerlights/lab-ca.pem", paths)
        self.assertIn("firmware/cheerlightsq/**", paths)

    def test_refuses_workstation_build(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "admitted"):
                builder.host_build()
            with self.assertRaisesRegex(RuntimeError, "admitted"):
                builder.cleanup()

    def test_container_phase_refuses_workstation(self):
        with self.assertRaisesRegex(RuntimeError, "isolated"):
            builder.prepare()
        with self.assertRaisesRegex(RuntimeError, "isolated"):
            builder.compile_client()

    def test_workspace_requires_numeric_run_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            with mock.patch.dict(os.environ, {"RUNNER_TEMP": temporary,
                                             "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2"}):
                self.assertEqual(builder.work_path(), Path(temporary).resolve() / "cheerlightsq-123-2-esp32")
                with mock.patch.object(builder, 'TARGET', 'esp32s2'):
                    self.assertEqual(builder.work_path(), Path(temporary).resolve() / "cheerlightsq-123-2-esp32s2")
                for bad in ("", "../123", "12/3", "123-2"):
                    with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": bad}):
                        with self.assertRaisesRegex(RuntimeError, "identity"):
                            builder.work_path()

    def layout(self, root, entries=None):
        entries = entries or {"0x1000": "boot.bin", "0x8000": "partitions.bin", "0x10000": "app.bin"}
        for name in ("boot.bin", "partitions.bin", "app.bin"):
            (root / name).write_bytes(b"nonempty-test-image")
        (root / "flasher_args.json").write_text(json.dumps({"flash_files": entries}))

    def test_complete_layout_hashes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.layout(root)
            parts = builder.check_layout(root)
            self.assertEqual([p["offset"] for p in parts], [4096, 32768, 65536])
            self.assertTrue(all(len(p["sha256"]) == 64 for p in parts))

    def test_rejects_empty_overlapping_oversized_and_missing_parts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.layout(root)
            (root / "app.bin").write_bytes(b"")
            with self.assertRaisesRegex(RuntimeError, "empty"):
                builder.check_layout(root)
            self.layout(root)
            with (root / "boot.bin").open("r+b") as image:
                image.truncate(0x8000)
            with self.assertRaisesRegex(RuntimeError, "Overlapping"):
                builder.check_layout(root)
            self.layout(root)
            with (root / "app.bin").open("r+b") as image:
                image.truncate(4194304)
            with self.assertRaisesRegex(RuntimeError, "out-of-flash"):
                builder.check_layout(root)
            self.layout(root, {"0x1000": "boot.bin"})
            with self.assertRaisesRegex(RuntimeError, "layout"):
                builder.check_layout(root)

    def test_rejects_external_or_symlink_images(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build = root / "build"
            build.mkdir()
            self.layout(build, {"0x1000": "../outside.bin"})
            (root / "outside.bin").write_bytes(b"external")
            with self.assertRaisesRegex(RuntimeError, "outside"):
                builder.check_layout(build)
            self.layout(build)
            (build / "boot.bin").unlink()
            (build / "boot.bin").symlink_to(build / "app.bin")
            with self.assertRaisesRegex(RuntimeError, "outside"):
                builder.check_layout(build)

    def test_source_has_no_classical_or_identity_bypass(self):
        source = (ROOT / "firmware/cheerlightsq/esp32/main/client.c").read_text()
        self.assertIn("MBEDTLS_SSL_VERIFY_REQUIRED", source)
        self.assertNotIn("MBEDTLS_SSL_VERIFY_NONE", source)
        self.assertIn("mbedtls_ssl_set_hostname(&ssl, HOST)", source)
        self.assertIn("profile.allowed_pks = MBEDTLS_X509_ID_FLAG(MBEDTLS_PK_SIGALG_MLDSA65)", source)
        self.assertIn("esp_wifi_set_storage(WIFI_STORAGE_RAM)", source)
        self.assertNotIn("nvs_flash_erase", source)
        self.assertNotIn("nvs_set_", source)
        self.assertNotIn("gpio_set_level", source)
        config = (ROOT / "firmware/cheerlightsq/esp32/sdkconfig.defaults").read_text()
        self.assertIn("CONFIG_ESP_COREDUMP_ENABLE_TO_NONE=y", config)
        self.assertIn("CONFIG_MBEDTLS_SSL_PROTO_TLS1_2=n", config)

    def test_rejects_mixed_tls_headers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            commands = [{"file": "/work/esp-pqc/components/mbedtls/mbedtls/library/ssl_tls.c",
                         "command": "cc -I/work/esp-pqc/components/mbedtls/mbedtls/include"}]
            (root / "compile_commands.json").write_text(json.dumps(commands))
            builder.check_headers(root)
            commands[0]["command"] += " -I/opt/esp/idf/components/mbedtls/mbedtls/include"
            (root / "compile_commands.json").write_text(json.dumps(commands))
            with self.assertRaisesRegex(RuntimeError, "mixed"):
                builder.check_headers(root)

    def test_security_preparation_refuses_wrong_or_modified_base(self):
        security = builder.esp_pqc_security
        with mock.patch.object(security, "git", return_value=b"unexpected\n"):
            with self.assertRaisesRegex(RuntimeError, "original"):
                security.apply(Path("unused"), Path("unused"))
        with mock.patch.object(security, "git", side_effect=[security.PQC_BASE.encode(), b"modified"]):
            with self.assertRaisesRegex(RuntimeError, "pristine"):
                security.apply(Path("unused"), Path("unused"))

    def test_security_verification_rejects_wrong_tree_and_unstaged_changes(self):
        security = builder.esp_pqc_security
        for result, message in ((b"unexpected", "tree"), (security.FIXED_TREE.encode(), "Unstaged")):
            with mock.patch.object(security, "git", side_effect=[security.PQC_BASE.encode(),
                                                                  b"", result, b"modified"]):
                with self.assertRaisesRegex(RuntimeError, message):
                    security.verify(Path("unused"))

    def test_security_merge_checks_preprocessor_balance(self):
        check = builder.esp_pqc_security.check_conditionals
        check(b"#if A\n#ifdef B\n#else\n#endif\n#elif C\n#endif\n")
        for source in (b"#endif\n", b"#if A\n", b"#else\n", b"#if A\n#endif\n#endif\n"):
            with self.assertRaisesRegex(RuntimeError, "Unbalanced"):
                check(source)

    def test_hybrid_state_patch_marks_only_successful_inputs(self):
        patch = (ROOT / "ci/esp-pqc-hybrid-state.patch").read_text()
        self.assertIn("a/library/ssl_tls13_client.c", patch)
        for marker in ("PRIVATE", "PEER"):
            self.assertEqual(patch.count(
                "+            MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_INPUT_EPHEMERAL_" + marker), 1)
        # Both additions follow the existing error return, not the attempted
        # operation; no existing check is removed or bypassed by this patch.
        self.assertEqual(patch.count("             return ret;\n         }"), 2)
        self.assertFalse(any(line.startswith("-") and not line.startswith("---")
                             for line in patch.splitlines()))

    def test_native_link_graph_reproduces_cycle_then_links_and_runs_fixed_helper(self):
        if not shutil.which("cmake") or not shutil.which("cc"):
            self.fail("Native CMake and C compiler required; no target firmware build")
        fixture = ROOT / "tests/fixtures/cheerlightsq-link"
        helper = ROOT / "firmware/cheerlightsq/cmake/LinkPqcArchives.cmake"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bad = subprocess.run(["cmake", "-S", str(fixture), "-B", str(root / "bad"),
                                  "-DBAD_DIRECT_LINK=ON", "-DCQ_HELPER=" + str(helper)],
                                 capture_output=True, text=True, timeout=30)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("cycle", bad.stderr)
            self.assertIn("OBJECT_LIBRARY", bad.stderr)
            subprocess.run(["cmake", "-S", str(fixture), "-B", str(root / "good"),
                            "-DCQ_HELPER=" + str(helper)], capture_output=True, check=True, timeout=30)
            built = subprocess.run(["cmake", "--build", str(root / "good"), "--parallel", "2"],
                                   capture_output=True, text=True, timeout=30)
            self.assertEqual(built.returncode, 0, (built.stdout + built.stderr)[-3000:])
            subprocess.run([str(root / "good/client")], check=True, timeout=10)

    def test_cleanup_needs_matching_owner_before_deletion(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "owner.json").write_text(json.dumps({"job": "another job"}))
            with mock.patch.object(builder, "guard"), mock.patch.object(builder.ci_runner, "main"), \
                    mock.patch.object(builder, "work_path", return_value=root), \
                    mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2"}):
                with self.assertRaisesRegex(RuntimeError, "ownership"):
                    builder.cleanup()
                self.assertTrue(root.exists())


if __name__ == "__main__":
    unittest.main()
