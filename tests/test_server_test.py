"""Offline tests of the live-runner verdicts; no network or credentials."""
import argparse
import io
import os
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
    def test_certificate_details_are_observed_and_cached(self):
        client = unittest.mock.Mock()
        client.groups = [0x11ec]
        cert = {"subject": ((("commonName", "mqtt.example.test"),),),
                "issuer": ((("commonName", "Test CA"),),),
                "subjectAltName": (("DNS", "mqtt.example.test"),),
                "notBefore": "Dec  3 14:39:22 2026 GMT", "notAfter": "Jan  2 14:39:22 2027 GMT"}
        client.tls.getpeercert.side_effect = lambda binary_form=False: b"test-public-der" if binary_form else cert
        client.tls.version.return_value = "TLSv1.3"
        client.tls.cipher.return_value = ("TLS_AES_256_GCM_SHA384", "TLSv1.3", 256)
        parsed = subprocess.CompletedProcess(["openssl"], 0, stdout=b"Public Key Algorithm: ML-DSA-65\nSignature Algorithm: ML-DSA-65\n")
        suite = server_test.Suite(argparse.Namespace(openssl="openssl"), "not-a-real-password")
        with patch("server_test.subprocess.run", return_value=parsed) as command:
            suite.remember_certificate(8090, client)
            suite.remember_certificate(8090, client)
        command.assert_called_once()
        observed = suite.endpoints["8090"]["certificate"]
        self.assertEqual(observed["issuer"], "commonName=Test CA")
        self.assertEqual(observed["public_key_algorithm"], "ML-DSA-65")
        self.assertEqual(observed["signature_algorithm"], "ML-DSA-65")
        self.assertEqual(len(observed["sha256"]), 64)
        self.assertNotIn("not-a-real-password", str(suite.endpoints))

    def test_certificate_inspection_failure_closes_verified_connection(self):
        client = unittest.mock.Mock()
        suite = server_test.Suite(argparse.Namespace(host="mqtt.example.test", cafile="ca.pem"), "unused")
        with patch("server_test.TLS", return_value=client), patch.object(suite, "remember_certificate", side_effect=ValueError("bad metadata")):
            with self.assertRaises(ValueError):
                suite.connect(8090)
        client.close.assert_called_once()

    def test_colour_modes_and_no_colour_environment(self):
        with patch("server_test.sys.stdout.isatty", return_value=True), patch.dict(os.environ, {"TERM": "xterm"}, clear=True):
            self.assertTrue(server_test.use_color("auto"))
            self.assertFalse(server_test.use_color("never"))
            with patch.dict(os.environ, {"NO_COLOR": "1"}):
                self.assertFalse(server_test.use_color("auto"))
                self.assertTrue(server_test.use_color("always"))
        with patch("server_test.sys.stdout.isatty", return_value=False):
            self.assertFalse(server_test.use_color("auto"))

    def test_coloured_report_keeps_explicit_status_words(self):
        out = io.StringIO()
        rows = [{"test": "HTTPS reject classical group", "status": status,
                 "observed": "server alert", "meaning": "Classical-only client must fail", "milliseconds": 1}
                for status in ("PASS", "FAIL", "ERROR")]
        with redirect_stdout(out):
            server_test.report(rows, color="always")
        for code, status in ((32, "PASS"), (31, "FAIL"), (33, "ERROR")):
            self.assertIn(f"\033[{code}m", out.getvalue())
            self.assertIn(status, out.getvalue())
        self.assertIn("Expected rejection", out.getvalue())

    def test_certificate_summary_distinguishes_tls_and_certificate_signatures(self):
        info = {"tls_version": "TLSv1.3", "key_exchange": server_test.GROUP,
                "handshake_signature": "mldsa65", "cipher": "TLS_AES_256_GCM_SHA384",
                "application": "HTTP/1.1 / HTTP 200", "certificate": {
                    "subject": "commonName=mqtt.example.test", "issuer": "commonName=Test CA",
                    "san": ["DNS:mqtt.example.test"], "public_key_algorithm": "ML-DSA-65",
                    "signature_algorithm": "ML-DSA-65", "valid_from": "Dec 3 2026 GMT",
                    "valid_until": "Jan 2 2027 GMT", "days_remaining": 29, "sha256": "a"*64,
                    "ca_and_hostname_verified": True}}
        row = {"test": "HTTPS PQC TLS", "status": "PASS", "observed": "verified",
               "meaning": "Authentication works", "milliseconds": 1}
        out = io.StringIO()
        with redirect_stdout(out):
            server_test.report([row], color="never", endpoints={"8090": info},
                               environment={"host": "mqtt.example.test", "https_port": 8090,
                                            "mqtt_port": 8890, "openssl_cli": "OpenSSL3.5", "python_tls": "OpenSSL3.5"})
        text = out.getvalue()
        for field in ("Protocol", "TLS authentication", "Certificate algorithms", "Test CA", "DNS / SAN", "Expires", "Leaf SHA256", "Trust"):
            self.assertIn(field, text)
        self.assertNotIn("\033[", text)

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
        self.assertIn("Observed: verified", out.getvalue())
        self.assertIn("Means: Authentication works", out.getvalue())
        self.assertIn("ERROR means no security conclusion", out.getvalue())
        self.assertIn("unwanted connection was refused", out.getvalue())

    def test_table_wraps_without_losing_details(self):
        observation = "TLS1.3 X25519MLKEM768 mldsa65 verified certificate and exact application delivery"
        row = {"test": "MQTTS reject classical signature", "status": "PASS",
               "observed": observation, "meaning": "Classical-only authentication must fail.",
               "milliseconds": 123}
        for width in (40, 60, 80, 120):
            out = io.StringIO()
            with self.subTest(width=width), redirect_stdout(out):
                server_test.report([row], width=width)
            lines = out.getvalue().splitlines()
            self.assertTrue(all(len(line) <= width for line in lines))
            flattened = " ".join(out.getvalue().split())
            self.assertIn(observation, flattened)
            self.assertIn(row["test"], flattened)
            self.assertIn("123 ms", flattened)


if __name__ == "__main__":
    unittest.main()
