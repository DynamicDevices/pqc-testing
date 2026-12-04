# SPDX-License-Identifier: MIT
"""WSS reporting and authenticated runner binding regressions. Assisted-by: Briar."""
import contextlib
import io
import unittest

from ci_runner import check_assignment
from server_test import report


class IntegrationTests(unittest.TestCase):
    def test_wss_report_uses_wss_port_and_certificate(self):
        output = io.StringIO()
        row = dict(test="WSS PQC TLS", status="PASS", observed="TLS1.3", meaning="test", milliseconds=1)
        environment = dict(host="example.test", openssl_cli="test", python_tls="test",
                           https_port=8090, mqtt_port=8890, wss_port=8891)
        with contextlib.redirect_stdout(output):
            report([row], color="never", environment=environment,
                   endpoints={"8891": {"application": "WSS / HTTP101", "tls_version": "TLSv1.3"}})
        self.assertIn("WebSocket tests (MQTT over PQC WSS) :8891", output.getvalue())
        self.assertIn("WSS / HTTP101", output.getvalue())
        self.assertNotIn(":8890", output.getvalue())

    def test_runner_requires_exact_authenticated_assignment(self):
        valid = dict(name="offline-tests", status="in_progress", runner_id=139,
                     runner_name="dd-esl-proxmox", runner_group_id=1)
        check_assignment([valid], "offline-tests")
        for field, value in (("runner_id", 140), ("runner_name", "other"),
                             ("runner_group_id", 2), ("status", "queued")):
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                check_assignment([{**valid, field: value}], "offline-tests")
        for jobs in ([], [valid, valid]):
            with self.assertRaises(RuntimeError):
                check_assignment(jobs, "offline-tests")
