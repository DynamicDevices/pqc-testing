"""Offline builder policy/packaging checks; no Docker, SDK or hardware access."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "ci/esp32_images.py"
spec = importlib.util.spec_from_file_location("esp32_images", PATH)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class ImageBuilderTests(unittest.TestCase):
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
        self.assertEqual(run.call_args_list[1].args[0], west + ["update", "--narrow"])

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
        self.assertEqual(set(builder.BOARDS), {"esp32", "esp32s3", "esp32c3"})
        self.assertEqual(builder.BOARDS["esp32"][2], 0x1000)
        self.assertEqual(builder.BOARDS["esp32s3"][2], 0)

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
