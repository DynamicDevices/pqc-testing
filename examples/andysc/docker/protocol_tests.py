#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Strict HTTPQ/MQTTQ protocol checks. No browser is driven by this script.

Default: hybrid X25519MLKEM768 AND ML-DSA-65 authentication, all25 strict checks.
--comparison-ecdsa explicitly selects17 legacy ECDSA comparison checks instead;
that profile does NOT meet the project's strict requirement. Never a fallback.
Assisted-by: Briar
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import sys

from server_test import Suite, report, validate_host, port_number
from transport_test import packet, send, string, require

DEMO_USERNAME = "pqc-demo"
DEMO_PASSWORD = "public-pqc-demo"  # Deliberately public, not a private credential.
TOPIC_PREFIX = "lab/browser/pqc-demo/"


class ProtocolSuite(Suite):
    def forbidden_publish(self, topic):
        with self.connect(self.options.wss_port) as client:
            require(self.mqtt_connection(client) == 0, "Demo authentication refused")
            send(client, 0x32, string(topic) + b"\x00\x03\x00public ACL probe")
            tag, body = packet(client)
            require(tag == 0x40 and body[:3] == b"\x00\x03\x87",
                    "Forbidden publication did not return Not authorised")
            send(client, 0xe0, b"")
        return "PUBACK 0x87: Not authorised"

    def anonymous(self):
        from transport_test import mqtt_connect
        with self.connect(self.options.wss_port) as client:
            reason = mqtt_connect(client, {"username": "", "password": ""}, secrets.token_hex(6))
            require(reason in (0x86, 0x87), "Empty demo credentials were not refused")
        return f"CONNACK 0x{reason:02x}: empty credentials refused"

    def run(self):
        for label, port in (("HTTPS", self.options.https_port), ("WSS", self.options.wss_port)):
            self.check(label + " hybrid PQC TLS",
                       "Verified hybrid exchange with classical ECDSA authentication, not ML-DSA.",
                       lambda p=port: self.openssl(p, "pqc"))
            for mode in ("classical group", "TLS1.2"):
                self.check(label + " reject " + mode,
                           "An actual server TLS alert must reject this unsupported profile.",
                           lambda p=port, m=mode: self.openssl(p, m))
            self.check(label + " reject wrong name", "Normal hostname verification is required.",
                       lambda p=port: self.certificate_rejection(p))
            self.check(label + " reject untrusted CA", "An empty trust store must reject the chain.",
                       lambda p=port: self.certificate_rejection(p, False))
        self.check("HTTPS page", "Verified HTTPS transfers the expected lab page.", self.https)
        self.check("WSS public demo round trip",
                   "Direct HTTP101/mqtt subprotocol, MQTT5 QoS1 exact delivery on a unique demo topic.",
                   lambda: self.mqtt_exchange(self.options.wss_port, TOPIC_PREFIX))
        self.check("WSS reject bad password", "Public login still requires the configured password.",
                   lambda: self.mqtt_bad_password(self.options.wss_port))
        self.check("WSS reject empty credentials", "No passwordless demo access.", self.anonymous)
        for label, prefix in (("private browser topics", "lab/browser/pqc-browser/"),
                              ("other lab topics", "lab/pqc-check/"),
                              ("system topics", "$SYS/")):
            self.check("WSS reject publish to " + label,
                       "The public account must not publish outside its own disposable subtree.",
                       lambda p=prefix: self.forbidden_publish(p + secrets.token_hex(8)))
        return self.rows


def comparison_main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="mqtt.dynamicdevices.co.uk", type=validate_host)
    parser.add_argument("--https-port", default=8091, type=port_number)
    parser.add_argument("--wss-port", default=8892, type=port_number)
    parser.add_argument("--cafile", type=Path, default=ssl.get_default_verify_paths().cafile,
                        help="Public system CA bundle, or an explicitly supplied CA PEM")
    parser.add_argument("--openssl", default="openssl")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--color", choices=("auto", "always", "never"), default="auto")
    options = parser.parse_args(argv)
    options.signature = "ecdsa_secp256r1_sha256"
    options.username, options.mqtt_port = DEMO_USERNAME, None
    try:
        if not options.cafile or not Path(options.cafile).is_file():
            parser.error("Supply a public CA bundle with --cafile")
        version = subprocess.run([options.openssl, "version"], capture_output=True,
                                 text=True, check=True, timeout=5).stdout.strip()
        match = re.match(r"OpenSSL (\d+)\.(\d+)\.", version)
        if not match or tuple(map(int, match.groups())) < (3, 5) or ssl.OPENSSL_VERSION_INFO[:2] < (3, 5):
            parser.error("Both Python ssl and the OpenSSL CLI require OpenSSL3.5+")
        suite = ProtocolSuite(options, DEMO_PASSWORD)
        rows = suite.run()
    except (OSError, subprocess.SubprocessError):
        parser.exit(2, "Client setup failed; check the public CA bundle and OpenSSL executable.\n")
    environment = {"host": options.host, "https_port": options.https_port, "wss_port": options.wss_port,
                   "openssl_cli": version, "python_tls": ssl.OPENSSL_VERSION,
                   "utc": datetime.now(timezone.utc).isoformat(),
                   "authentication": "Classical public-CA ECDSA; NOT ML-DSA",
                   "demo_account": "Public; messages readable/injectable by anyone"}
    if options.json:
        print(json.dumps({"environment": environment, "endpoints": suite.endpoints, "tests": rows}, indent=2))
    else:
        print("HTTPQ/MQTTQ PUBLIC-CA PROFILE: hybrid PQC exchange; CLASSICAL ECDSA authentication.")
        print("PUBLIC DEMO: anyone can read/inject demo messages. Never send secrets.\n")
        report(rows, color=options.color, endpoints=suite.endpoints, environment=environment)
    return 2 if any(r["status"] == "ERROR" for r in rows) else int(any(r["status"] == "FAIL" for r in rows))


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if '--comparison-ecdsa' in args:
        args.remove('--comparison-ecdsa')
        return comparison_main(args)
    from server_test import main as strict_main
    if not any(a == '--host' or a.startswith('--host=') for a in args):
        args += ['--host', 'mqtt.dynamicdevices.co.uk']
    if '--help' in args or '-h' in args:
        print(__doc__)
    return strict_main(args)


if __name__ == "__main__":
    raise SystemExit(main())

