"""Offline tests of the live-runner verdicts; no network or credentials."""
import argparse
import io
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import server_test
import transport_test


POSITIVE = """Protocol version: TLSv1.3
Signature type: mldsa65
Verification: OK
Negotiated TLS1.3 group: X25519MLKEM768
Ciphersuite: TLS_AES_256_GCM_SHA384
"""


class HandshakeTests(unittest.TestCase):
    def result(self, code, text):
        return subprocess.CompletedProcess(["openssl"], code, stdout="", stderr=text)

    def test_positive_needs_all_negotiated_evidence(self):
        value = server_test.handshake_result(self.result(0, POSITIVE), True)
        self.assertIn("mldsa65", value)
        self.assertIn("X25519MLKEM768", value)
        for line in POSITIVE.splitlines()[:4]:
            with self.subTest(missing=line), self.assertRaises(RuntimeError):
                server_test.handshake_result(self.result(0, POSITIVE.replace(line, "")), True)

    def test_classical_acceptance_is_failure(self):
        with self.assertRaises(RuntimeError):
            server_test.handshake_result(self.result(0, POSITIVE), False)

    def test_positive_network_failure_is_not_behaviour_verdict(self):
        with self.assertRaises(OSError):
            server_test.handshake_result(self.result(1, "Connection refused"), True)
        with self.assertRaises(RuntimeError):
            server_test.handshake_result(self.result(1, "alert handshake failure"), True)

    def test_fatal_alert_is_expected_rejection(self):
        for message in ("ssl/tls alert handshake failure", "tlsv1 alert protocol version"):
            self.assertIn("rejection", server_test.handshake_result(self.result(1, message), False))

    def test_network_and_local_setup_failure_are_not_rejections(self):
        for message in ("Connection refused", "unknown group", "unexpected eof", "certificate verify failed"):
            with self.subTest(message=message), self.assertRaises(OSError):
                server_test.handshake_result(self.result(1, message), False)

    def test_openssl_timeout_is_error_not_pass(self):
        options = argparse.Namespace(host="mqtt.example.test", cafile="ca.pem", openssl="openssl")
        suite = server_test.Suite(options, "not-a-real-password")
        with patch("server_test.subprocess.run", side_effect=subprocess.TimeoutExpired("openssl", 10)):
            suite.check("reject", "Timeouts prove nothing", lambda: suite.openssl(8890, "classical group"))
        self.assertEqual(suite.rows[0]["status"], "ERROR")
        self.assertNotIn("not-a-real-password", str(suite.rows))


class RunnerTests(unittest.TestCase):
    def test_distinct_failure_and_operational_error(self):
        suite = server_test.Suite(None, "not-a-real-password")
        def fail():
            raise RuntimeError("Wrong observed behaviour")
        def error():
            raise ConnectionRefusedError("Host unreachable")
        suite.check("behaviour", "Must fail", fail)
        suite.check("connection", "Must error", error)
        self.assertEqual([x["status"] for x in suite.rows], ["FAIL", "ERROR"])

    def test_host_validation_rejects_urls_and_injection(self):
        self.assertEqual(server_test.validate_host("mqtt.example.test."), "mqtt.example.test")
        for value in ("https://example.test", "example.test:8090", "example.test\r\nX: y", "-host", "", "a..b"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                server_test.validate_host(value)

    def test_port_validation(self):
        self.assertEqual(server_test.port_number("8890"), 8890)
        for value in ("0", "65536", "not-a-number"):
            with self.assertRaises(argparse.ArgumentTypeError):
                server_test.port_number(value)

    def test_mqtt_packet_length_is_bounded(self):
        class Fake:
            data = bytearray(b"\x30" + transport_test.varint(65537))
            def exact(self, count):
                result = bytes(self.data[:count]); del self.data[:count]
                return result
        with self.assertRaisesRegex(RuntimeError, "exceeds"):
            transport_test.packet(Fake())

    def test_table_explains_negative_pass_and_errors(self):
        out = io.StringIO()
        with redirect_stdout(out):
            server_test.report([{"test": "TLS", "status": "PASS", "observed": "verified",
                                 "meaning": "Authentication works", "milliseconds": 1}])
        self.assertIn("WHAT IT MEANS", out.getvalue())
        self.assertIn("ERROR means no security conclusion", out.getvalue())
        self.assertIn("unwanted connection was refused", out.getvalue())


if __name__ == "__main__":
    unittest.main()
