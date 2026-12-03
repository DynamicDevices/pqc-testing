#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test an authorised strict-PQC HTTPS/MQTTS lab, with explained results.

Uses Python's verified TLS plus OpenSSL for explicit group/signature controls.
Not a Zephyr client, compliance assessment or production security audit.
Assisted-by: Briar
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import time

from transport_test import TLS, group_check, mqtt_connect, packet, send, string

GROUP = "X25519MLKEM768"
SIGNATURE = "mldsa65"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def validate_host(value):
    labels = value.rstrip(".").split(".")
    if len(value) > 253 or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", x) for x in labels):
        raise argparse.ArgumentTypeError("Use a DNS hostname without a scheme, port or path")
    return value.rstrip(".")


def port_number(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Port must be an integer") from error
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("Port must be 1..65535")
    return number


def handshake_result(result, positive):
    """Require actual negotiation or a server alert, never mere nonzero exit."""
    text = result.stdout + result.stderr
    if positive:
        if result.returncode:
            if re.search(r"alert (handshake failure|protocol version)\b", text, re.I):
                raise RuntimeError("Server rejected the required PQC handshake")
            raise OSError("Verified PQC handshake unavailable: client, network or certificate error")
        expected = ("Protocol version: TLSv1.3", "Verification: OK",
                    "Negotiated TLS1.3 group: " + GROUP, "Signature type: " + SIGNATURE)
        require(all(line in text.splitlines() for line in expected),
                "Missing negotiated TLS/group/signature/verification evidence")
        cipher = next((x.split(": ", 1)[1] for x in text.splitlines() if x.startswith("Ciphersuite: ")), "unknown")
        return f"TLS1.3; {GROUP}; {SIGNATURE}; {cipher}"
    if result.returncode == 0:
        raise RuntimeError("Classical-only client was accepted")
    if re.search(r"alert (handshake failure|protocol version)\b", text, re.I):
        return "Server sent fatal TLS rejection alert"
    raise OSError("No expected server TLS alert: transport, client setup or other TLS failure")


class Suite:
    def __init__(self, options, password):
        self.options, self.password = options, password
        self.rows = []

    def check(self, name, meaning, action):
        started = time.monotonic()
        try:
            detail, status = action(), "PASS"
        except RuntimeError as error:
            detail, status = str(error), "FAIL"
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            # Do not echo arbitrary subprocess arguments or secret payloads.
            detail, status = type(error).__name__ + ": client/network/setup error", "ERROR"
        self.rows.append({"test": name, "status": status, "observed": detail,
                          "meaning": meaning, "milliseconds": round((time.monotonic()-started)*1000)})

    def connect(self, port, **kwargs):
        return TLS(port, str(self.options.cafile), hostname=kwargs.pop("hostname", self.options.host),
                   address=self.options.host, **kwargs)

    def openssl(self, port, mode):
        base = [self.options.openssl, "s_client", "-connect", f"{self.options.host}:{port}",
                "-servername", self.options.host, "-verify_hostname", self.options.host,
                "-verify_return_error", "-CAfile", str(self.options.cafile), "-brief"]
        profiles = {
            "pqc": ["-tls1_3", "-groups", GROUP, "-sigalgs", SIGNATURE],
            "classical group": ["-tls1_3", "-groups", "X25519", "-sigalgs", SIGNATURE],
            "classical signature": ["-tls1_3", "-groups", GROUP, "-sigalgs", "rsa_pss_rsae_sha256"],
            "TLS1.2": ["-tls1_2"],
        }
        result = subprocess.run(base + profiles[mode], input="", text=True, capture_output=True, timeout=10)
        return handshake_result(result, positive=mode == "pqc")

    def certificate_rejection(self, port, hostname=True):
        options = {"hostname": "wrong-hostname.invalid"} if hostname else {"trust": False}
        try:
            with self.connect(port, **options):
                pass
        except ssl.SSLCertVerificationError as error:
            allowed = (62,) if hostname else (18, 19, 20, 21)
            require(error.verify_code in allowed, "Unexpected certificate verification failure")
            return f"Certificate verification rejected (code {error.verify_code})"
        raise RuntimeError("Untrusted certificate or wrong hostname was accepted")

    def https(self):
        with self.connect(self.options.https_port) as client:
            group_check(client, GROUP)
            cert = client.tls.getpeercert()
            fingerprint = hashlib.sha256(client.tls.getpeercert(binary_form=True)).hexdigest()
            request = f"GET / HTTP/1.1\r\nHost: {self.options.host}:{self.options.https_port}\r\nConnection: close\r\n\r\n"
            client.write(request.encode("ascii"))
            response = bytearray()
            deadline = time.monotonic() + 10
            while True:
                require(time.monotonic() < deadline, "HTTP response deadline exceeded")
                chunk = client.read()
                if not chunk:
                    break
                response.extend(chunk)
                require(len(response) <= 65536, "HTTP response exceeds test limit")
            headers, separator, body = bytes(response).partition(b"\r\n\r\n")
            require(separator and re.match(rb"HTTP/1\.[01] 200(?: |\r|$)", headers), "HTTPS did not return HTTP 200")
            require(b"PQC lab: TLS 1.3" in body, "Missing expected PQC lab test page")
            return (f"HTTP 200; page matched; group 0x11ec; leaf SHA256 {fingerprint[:16]}…; "
                    f"expires {cert.get('notAfter', 'unknown')}")

    def mqtt_connection(self, client, password=None):
        group_check(client, GROUP)
        return mqtt_connect(client, {"username": self.options.username, "password": self.password},
                            secrets.token_hex(6), password=password)

    def mqtt_exchange(self):
        topic = "lab/pqc-check/" + secrets.token_hex(8)
        message = b"PQC authenticated MQTT5 publish/subscribe " + secrets.token_bytes(16)
        with self.connect(self.options.mqtt_port) as subscriber, self.connect(self.options.mqtt_port) as publisher:
            require(self.mqtt_connection(subscriber) == 0 and self.mqtt_connection(publisher) == 0,
                    "Valid MQTT credentials were refused")
            send(subscriber, 0x82, b"\x00\x01\x00" + string(topic) + b"\x01")
            tag, body = packet(subscriber)
            require(tag == 0x90 and body == b"\x00\x01\x00\x01", "QoS1 subscription not granted")
            send(publisher, 0x32, string(topic) + b"\x00\x02\x00" + message)
            tag, body = packet(publisher)
            require(tag == 0x40 and body[:2] == b"\x00\x02" and (len(body) == 2 or body[2] == 0),
                    "QoS1 publication not acknowledged")
            tag, body = packet(subscriber)
            require(tag == 0x32 and len(body) >= 5, "Missing QoS1 delivery")
            size = int.from_bytes(body[:2], "big")
            require(body[2:2+size] == topic.encode() and body[4+size:5+size] == b"\x00"
                    and body[5+size:] == message, "Delivered MQTT topic/properties/payload differ")
            send(subscriber, 0x40, body[2+size:4+size])
            send(publisher, 0xe0, b"")
            send(subscriber, 0xe0, b"")
        return f"MQTT5; QoS1; {len(message)} bytes delivered exactly; group 0x11ec"

    def mqtt_bad_password(self):
        with self.connect(self.options.mqtt_port) as client:
            reason = self.mqtt_connection(client, "invalid-" + secrets.token_hex(20))
            require(reason in (0x86, 0x87), "Invalid MQTT password was not refused")
            return f"CONNACK 0x{reason:02x}: bad credentials/not authorised"

    def mqtt_acl(self):
        with self.connect(self.options.mqtt_port) as client:
            require(self.mqtt_connection(client) == 0, "Valid MQTT credentials were refused")
            send(client, 0x32, string("forbidden/pqc-check/" + secrets.token_hex(8)) + b"\x00\x03\x00denied")
            tag, body = packet(client)
            require(tag == 0x40 and body[:3] == b"\x00\x03\x87", "Forbidden publish did not return Not authorised")
            send(client, 0xe0, b"")
        return "PUBACK 0x87: Not authorised"

    def run(self):
        for label, port in (("HTTPS", self.options.https_port), ("MQTTS", self.options.mqtt_port)):
            self.check(label + " PQC TLS", "Verified hybrid key exchange AND ML-DSA-65 server authentication.",
                       lambda p=port: self.openssl(p, "pqc"))
            for mode, meaning in (
                ("classical group", "X25519-only key exchange must fail: no classical-only fallback."),
                ("classical signature", "RSA-only authentication must fail: ML-DSA-65 capability is required."),
                ("TLS1.2", "Older TLS protocol must fail: this listener requires TLS1.3.")):
                self.check(label + " reject " + mode, meaning, lambda p=port, m=mode: self.openssl(p, m))
            self.check(label + " reject wrong name", "Client must reject a certificate for another DNS name.",
                       lambda p=port: self.certificate_rejection(p))
            self.check(label + " reject untrusted CA", "Client with an empty trust store must reject the lab chain.",
                       lambda p=port: self.certificate_rejection(p, False))
        self.check("HTTPS page", "A verified Python TLS connection transfers the expected lab page.", self.https)
        self.check("MQTT publish/subscribe", "Real authenticated delivery, not merely a successful TLS handshake.", self.mqtt_exchange)
        self.check("MQTT reject bad password", "TLS encryption does not replace MQTT authentication.", self.mqtt_bad_password)
        self.check("MQTT reject forbidden topic", "Test user may publish to lab/#, not arbitrary broker topics.", self.mqtt_acl)
        return self.rows


def report(rows):
    print("\nTEST | RESULT | OBSERVED | WHAT IT MEANS")
    print("-" * 100)
    for row in rows:
        print(f"{row['test']} | {row['status']} | {row['observed']} ({row['milliseconds']} ms) | {row['meaning']}")
    counts = {status: sum(x["status"] == status for x in rows) for status in ("PASS", "FAIL", "ERROR")}
    print("\n" + "; ".join(f"{v} {k}" for k, v in counts.items()))
    print("PASS on a rejection test means the unwanted connection was refused for the expected reason.")
    print("ERROR means no security conclusion: fix client setup/network and rerun. This is not a compliance certificate.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, type=validate_host)
    parser.add_argument("--https-port", type=port_number, default=8090)
    parser.add_argument("--mqtt-port", type=port_number, default=8890)
    parser.add_argument("--cafile", type=Path, required=True, help="Trusted public lab CA PEM (obtained independently)")
    parser.add_argument("--username", default="pqc-test")
    parser.add_argument("--password-file", type=Path, help="Password file; otherwise read PQC_MQTT_PASSWORD")
    parser.add_argument("--openssl", default="openssl", help="OpenSSL 3.5+ CLI")
    parser.add_argument("--json", action="store_true", help="Print structured results instead of the table")
    options = parser.parse_args(argv)
    try:
        password = options.password_file.read_text().rstrip("\r\n") if options.password_file else os.environ.get("PQC_MQTT_PASSWORD", "")
        if not password or any(x in password for x in ("\r", "\n", "\0")):
            parser.error("Supply a single-line password file or PQC_MQTT_PASSWORD")
        if not options.cafile.is_file():
            parser.error("CA PEM file does not exist")
        version = subprocess.run([options.openssl, "version"], capture_output=True, text=True, check=True, timeout=5).stdout.strip()
        match = re.match(r"OpenSSL (\d+)\.(\d+)\.", version)
        if not match or tuple(map(int, match.groups())) < (3, 5) or ssl.OPENSSL_VERSION_INFO[:2] < (3, 5):
            parser.error("Both the OpenSSL CLI and Python ssl library must use OpenSSL 3.5+")
        suite = Suite(options, password)
        rows = suite.run()
    except (OSError, subprocess.SubprocessError):
        parser.exit(2, "Client setup failed: check CA/password file access and OpenSSL executable.\n")
    metadata = {"host": options.host, "https_port": options.https_port, "mqtt_port": options.mqtt_port,
                "openssl_cli": version, "python_tls": ssl.OPENSSL_VERSION,
                "utc": datetime.now(timezone.utc).isoformat()}
    if options.json:
        print(json.dumps({"environment": metadata, "tests": rows}, indent=2))
    else:
        print(f"Strict-PQC lab: {options.host}; HTTPS {options.https_port}; MQTTS {options.mqtt_port}")
        print(f"CLI: {version}\nPython TLS: {ssl.OPENSSL_VERSION}")
        report(rows)
    return 2 if any(row["status"] == "ERROR" for row in rows) else int(any(row["status"] == "FAIL" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
