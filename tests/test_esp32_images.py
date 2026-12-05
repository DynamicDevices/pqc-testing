"""Offline builder policy/packaging checks; no Docker, SDK or hardware access."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

PATH = Path(__file__).resolve().parents[1] / "ci/esp32_images.py"
spec = importlib.util.spec_from_file_location("esp32_images", PATH)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class ImageBuilderTests(unittest.TestCase):
    def test_exact_digest_image_is_pulled_only_when_missing(self):
        for returncode in (0, 1):
            with self.subTest(returncode=returncode), \
                    patch.object(builder.subprocess, "run", return_value=types.SimpleNamespace(returncode=returncode)) as inspect, \
                    patch.object(builder, "command") as run:
                builder.ensure_image()
                inspect.assert_called_once_with(["docker", "image", "inspect", builder.IMAGE], capture_output=True, timeout=20)
                if returncode:
                    run.assert_called_once_with(["docker", "pull", builder.IMAGE], timeout=900)
                else:
                    run.assert_not_called()

    def test_profiles_share_build_tree_but_package_baseline_before_reconfiguration(self):
        for board in builder.BOARDS:
            events = []
            with self.subTest(board=board), patch.object(builder, "container_guard"), \
                    patch.object(Path, "read_text", side_effect=['a' * 40, '1.0.1']), \
                    patch.dict(os.environ, {'ZEPHYR_SDK_INSTALL_DIR': '/sdk'}), \
                    patch.object(builder, "command", side_effect=lambda args, **kw: events.append(args)), \
                    patch.object(builder, "package", side_effect=lambda b, p, d, out, h: events.append(('package', b, p, d, h))):
                builder.build_container(board)
            configured = [e for e in events if isinstance(e, list) and
                          any(flag in e for flag in ('-DPQC_ENABLED=OFF', '-DPQC_ENABLED=ON'))]
            self.assertEqual(len(configured), 2)
            self.assertEqual(configured[0][configured[0].index('-B') + 1], '/work/build-' + board)
            self.assertEqual(configured[0][configured[0].index('-B') + 1], configured[1][configured[1].index('-B') + 1])
            baseline = next(e for e in events if isinstance(e, tuple) and e[2] == 'baseline')
            signature = next(e for e in events if isinstance(e, tuple) and e[2] == 'mldsa44')
            self.assertLess(events.index(baseline), events.index(configured[1]))
            self.assertLess(events.index(configured[1]), events.index(signature))
            self.assertEqual(baseline[3], signature[3])
            self.assertEqual(baseline[4], 'a' * 40)

    def test_complete_zephyr_requirements_installed_in_build_interpreter(self):
        with patch.object(builder, "command") as run:
            builder.install_zephyr_requirements("/work/.venv/bin/python")
        self.assertEqual(run.call_args_list[0].args[0], [
            "/work/.venv/bin/python", "-m", "pip", "install", "-r",
            "/work/zephyr/scripts/requirements-base.txt"])
        self.assertEqual(run.call_args_list[1].args[0], [
            "/work/.venv/bin/python", "-c", "import jsonschema, elftools, yaml, pykwalify, west"])

    def test_imported_modules_use_filtered_full_update(self):
        west = ["/work/.venv/bin/python", "-m", "west"]
        with patch.object(builder, "command") as run:
            builder.update_imported_modules(west)
        self.assertEqual(run.call_args_list[0].args[0], west + [
            "config", "--", "manifest.project-filter", "-.*,+zephyr,+hal_espressif,+hal_xtensa"])
        self.assertEqual(run.call_args_list[1].args[0], west + ["update", "--narrow", "--fetch-opt=--depth=1"])

    def test_build_tools_installed_for_the_exact_build_interpreter(self):
        with patch.object(builder, "command") as run:
            builder.install_build_tools("/work/.venv/bin/python")
        self.assertEqual(run.call_args_list[0].args[0], [
            "/work/.venv/bin/python", "-m", "pip", "install",
            "west==1.5.0", "esptool==5.2.0"])
        self.assertEqual(run.call_args_list[1].args[0], [
            "/work/.venv/bin/python", "-m", "west", "--version"])

    def job(self, **changes):
        return dict(name="runner-preflight", status="in_progress", runner_id=139,
                    runner_name="dd-esl-proxmox", runner_group_id=1, **changes)

    def test_registered_runner_binding(self):
        builder.check_assignment([self.job()], "runner-preflight")
        for field, value in (("runner_id", 140), ("runner_name", "other"), ("runner_group_id", 2)):
            job = self.job(); job[field] = value
            with self.assertRaises(RuntimeError):
                builder.check_assignment([job], "runner-preflight")

    def test_missing_duplicate_or_completed_assignment_denied(self):
        for jobs in ([], [self.job(), self.job()], [dict(self.job(), status="completed")]):
            with self.assertRaises(RuntimeError):
                builder.check_assignment(jobs, "runner-preflight")

    def test_no_local_or_hosted_fallback(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(RuntimeError):
            builder.guard_environment()

    def test_matrix_has_no_esp8266_or_native_sim(self):
        self.assertEqual(set(builder.BOARDS), {"esp32", "esp32s3", "esp32c3", "esp32s2mini"})
        self.assertEqual(builder.BOARDS["esp32"][2], 0x1000)
        self.assertEqual(builder.BOARDS["esp32s3"][2], 0)

    def test_s2mini_target_layout_and_native_usb(self):
        self.assertEqual(builder.BOARDS["esp32s2mini"],
                         ("esp32s2_lolin_mini/esp32s2", "esp32s2", 0x1000))
        args = builder.board_build_args("esp32s2mini")
        self.assertIn("-DSNIPPET=cdc-acm-console", args)
        self.assertIn("s2mini.conf", args[0])
        self.assertIn("s2mini.overlay", args[2])
        self.assertTrue(args[2].startswith("-DDTC_OVERLAY_FILE="))
        for board in ("esp32", "esp32c3", "esp32s3"):
            self.assertEqual(builder.board_build_args(board),
                             ["-DEXTRA_CONF_FILE=" + str(builder.ROOT / "ci/esp32.conf")])

    def test_release_pins_are_consistent(self):
        import simulator_test
        self.assertEqual(builder.ZEPHYR, "41d10b59730406bbab4ca9f1fbbe9e96aafb4966")
        self.assertEqual(simulator_test.PIN, builder.ZEPHYR)
        self.assertIn("revision: " + builder.ZEPHYR, (builder.ROOT / "west.yml").read_text())

    def test_usb_backport_only_applied_to_s2_at_exact_bases(self):
        with patch.object(builder, "command") as run, patch.object(builder.subprocess, "check_output") as read:
            builder.apply_board_patches("esp32s3")
            run.assert_not_called()
            read.assert_not_called()
            read.side_effect = [revision + "\n" for _, revision, _ in builder.s2mini_patch_specs()]
            builder.apply_board_patches("esp32s2mini")
            self.assertEqual(run.call_count, 4)
            for check, apply in zip(run.call_args_list[::2], run.call_args_list[1::2]):
                self.assertIn("--check", check.args[0])
                self.assertNotIn("--check", apply.args[0])
        with patch.object(builder, "command") as run, \
             patch.object(builder.subprocess, "check_output", return_value="wrong\n"):
            with self.assertRaisesRegex(RuntimeError, "Wrong source revision"):
                builder.apply_board_patches("esp32s2mini")
            run.assert_not_called()

    def test_patch_check_failure_stops_before_mutation(self):
        with patch.object(builder.subprocess, "check_output", return_value=builder.ZEPHYR + "\n"), \
             patch.object(builder, "command", side_effect=builder.subprocess.CalledProcessError(1, "git apply")) as run:
            with self.assertRaises(builder.subprocess.CalledProcessError):
                builder.apply_board_patches("esp32s2mini")
            self.assertEqual(run.call_count, 1)
            self.assertIn("--check", run.call_args.args[0])

    def test_s2mini_rejects_wrong_flash_console_psram_or_stack_policy(self):
        good = dict(CONFIG_ESP_SIMPLE_BOOT="y", CONFIG_SOC='"esp32s2"',
                    CONFIG_CDC_ACM_SERIAL_INITIALIZE_AT_BOOT="y",
                    CONFIG_STACK_SENTINEL="y")
        # A modern configuration without legacy CONFIG_FLASH_SIZE must be accepted.
        builder.check_s2mini_policy(good, 4 * 1024 * 1024)
        with self.assertRaisesRegex(RuntimeError, "S2 Mini requires"):
            builder.check_s2mini_policy(good, 8 * 1024 * 1024)
        for key, value in (("CONFIG_CDC_ACM_SERIAL_INITIALIZE_AT_BOOT", "n"),
                           ("CONFIG_ESP_SPIRAM", "y"), ("CONFIG_STACK_SENTINEL", "n")):
            with self.subTest(key=key):
                with self.assertRaisesRegex(RuntimeError, "S2 Mini requires"):
                    builder.check_s2mini_policy(dict(good, **{key: value}), 4 * 1024 * 1024)

    def test_compiled_flash_size_uses_chosen_node_and_rejects_bad_reg(self):
        reg = Mock()
        flash = types.SimpleNamespace(props={"reg": reg})
        chosen = types.SimpleNamespace(props={"zephyr,flash": Mock()})
        chosen.props["zephyr,flash"].to_path.return_value = flash
        tree = Mock()
        tree.get_node.return_value = chosen
        module = types.ModuleType("devicetree.dtlib")
        module.DT = Mock(return_value=tree)
        with patch.dict(builder.sys.modules, {"devicetree": types.ModuleType("devicetree"),
                                             "devicetree.dtlib": module}), \
             patch.object(builder.sys, "path", list(builder.sys.path)):
            reg.to_nums.return_value = [0, 4 * 1024 * 1024]
            self.assertEqual(builder.compiled_flash_bytes(Path("effective.dts")), 4 * 1024 * 1024)
            tree.get_node.assert_called_with("/chosen")
            for cells in ([4 * 1024 * 1024], [1, 4 * 1024 * 1024], [0, 0, 4 * 1024 * 1024]):
                reg.to_nums.return_value = cells
                with self.assertRaisesRegex(RuntimeError, "Unexpected flash"):
                    builder.compiled_flash_bytes(Path("effective.dts"))

    def test_container_is_nonroot_confined_and_has_independent_timeout(self):
        with patch.object(builder, "command") as run, patch.object(builder.subprocess, "run") as stop, \
             patch.object(builder.os, "getuid", return_value=1000), patch.object(builder.os, "getgid", return_value=1000):
            builder.docker(Path("/tmp/pqc-esp32-1-1-esp32"), ["python3", "test.py"], seconds=45)
        args = run.call_args.args[0]
        self.assertIn("--cap-drop=ALL", args)
        self.assertIn("--security-opt=no-new-privileges", args)
        self.assertIn("--read-only", args)
        self.assertIn("1000:1000", args)
        self.assertIn("--network=none", args)
        self.assertIn("45s", args)
        self.assertFalse(any("docker.sock" in value for value in args))
        self.assertNotIn("--privileged", args)
        stop.assert_called_once()

    def test_container_stopped_after_client_timeout(self):
        with patch.object(builder, "command", side_effect=builder.subprocess.TimeoutExpired("docker", 10)), \
             patch.object(builder.subprocess, "run") as stop:
            with self.assertRaises(builder.subprocess.TimeoutExpired):
                builder.docker(Path("/tmp/pqc-esp32-1-1-esp32"), ["false"])
        stop.assert_called_once()

    def test_cleanup_refuses_unowned_workspace(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(builder, "guard_environment"), \
             patch.dict(os.environ, RUNNER_TEMP=temp, GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1"):
            path = Path(temp) / "pqc-esp32-1-1-esp32"
            path.mkdir(); (path / "owner.json").write_text(json.dumps({"repository": "other"}))
            with self.assertRaises(RuntimeError):
                builder.cleanup("esp32")
            self.assertTrue(path.exists())
