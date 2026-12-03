"""Offline verdict/CLI checks: no credentials, network or Zephyr SDK required."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import simulator_test as sim


def output(status="PASS"):
    n = len(sim.CASES)
    return "\n".join(f"SIM_RESULT {status} {name}" for name in sorted(sim.CASES)) + (
        f"\nSIM_SUMMARY PASS={n if status == 'PASS' else 0} FAIL={n if status == 'FAIL' else 0} ERROR={n if status == 'ERROR' else 0}\n")


class SimulatorVerdicts(unittest.TestCase):
    def test_complete_success(self):
        self.assertEqual(sim.results(output(), 0)["counts"]["PASS"], 10)

    def test_explicit_fail_and_error(self):
        for status, code in (("FAIL", 1), ("ERROR", 2)):
            self.assertEqual(sim.results(output(status), code)["exit"], code)

    def test_crash_is_not_pass(self):
        with self.assertRaises(RuntimeError):
            sim.results(output(), -11)

    def test_missing_result_is_not_pass(self):
        with self.assertRaises(RuntimeError):
            sim.results("\n".join(output().splitlines()[1:]), 0)

    def test_duplicate_is_not_pass(self):
        with self.assertRaises(RuntimeError):
            sim.results(output() + "SIM_RESULT PASS https-pqc-transfer\n", 0)

    def test_unknown_test_is_not_pass(self):
        with self.assertRaises(RuntimeError):
            sim.results(output().replace("https-pqc-transfer", "unrelated"), 0)

    def test_summary_required_and_consistent(self):
        for text in (output().replace("PASS=10", "PASS=9"), output().split("SIM_SUMMARY")[0],
                     output() + "SIM_SUMMARY PASS=10 FAIL=0 ERROR=0\n"):
            with self.assertRaises(RuntimeError):
                sim.results(text, 0)

    def test_hostname_rejects_request_injection(self):
        for name in ("example.test\r\nAuthorization: secret", "https://example.test", "example.test:8090", "-bad.test"):
            with self.assertRaises(argparse.ArgumentTypeError):
                sim.hostname(name)
        self.assertEqual(sim.hostname("mqtt.example.test"), "mqtt.example.test")

    def test_port_bounds(self):
        for value in ("0", "65536"):
            with self.assertRaises(argparse.ArgumentTypeError):
                sim.port(value)


class ApplicationProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("C compiler needed for application protocol fixtures")
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.binary = str(Path(cls.temp.name) / "application-test")
        subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I" + str(sim.ROOT / "tests/fixtures"),
                        "-I" + str(sim.ROOT / "simulator/src"),
                        str(sim.ROOT / "simulator/src/main.c"),
                        str(sim.ROOT / "tests/fixtures/simulator_transport.c"),
                        "-o", cls.binary], capture_output=True, check=True, timeout=30)

    def run_fixture(self, fault=""):
        p = subprocess.run([self.binary], env=dict(os.environ, PQC_SIM_FIXTURE=fault),
                           capture_output=True, text=True, timeout=5)
        return sim.results(p.stdout, p.returncode)

    def test_fragmented_https_and_mqtt(self):
        self.assertEqual(self.run_fixture()["counts"]["PASS"], 10)

    def test_transport_failure_is_error(self):
        self.assertEqual(self.run_fixture("network-error")["counts"]["ERROR"], 10)

    def test_classical_acceptance_is_failure(self):
        self.assertEqual(self.run_fixture("classical-accepted")["counts"]["FAIL"], 6)

    def test_wrong_mqtt_payload_is_failure(self):
        self.assertEqual(self.run_fixture("wrong-payload")["counts"]["FAIL"], 1)
