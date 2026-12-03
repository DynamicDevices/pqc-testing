#!/usr/bin/env python3
"""Disposable ML-DSA-65 lab PKI and strict hybrid TLS certificate proof.

Loopback TLS only, not a deployed MQTT listener or production CA.
Assisted-by: Briar
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import transport_test as lab

OUT = lab.ROOT / "build-certificate"
HOSTNAME = os.environ.get("PQC_TEST_HOSTNAME", "mqtt.example.test")
if len(HOSTNAME) > 253 or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                                   for label in HOSTNAME.split(".")):
    raise ValueError("PQC_TEST_HOSTNAME must be a DNS hostname")


def command(args):
    with (OUT / "setup.log").open("a") as output:
        subprocess.run([str(x) for x in args], check=True, stdout=output,
                       stderr=subprocess.STDOUT, timeout=15)


def probe(port, ca, name, groups=lab.HYBRID, sigalgs="mldsa65", hostname=HOSTNAME,
          expect="success"):
    args = ["openssl", "s_client", "-connect", f"127.0.0.1:{port}",
            "-servername", HOSTNAME, "-verify_hostname", hostname,
            "-verify_return_error", "-CAfile", str(ca), "-tls1_3",
            "-groups", groups, "-sigalgs", sigalgs, "-brief", "-ign_eof"]
    response = subprocess.run(args, input=b"GET /proof.txt HTTP/1.0\r\nHost: " + HOSTNAME.encode() + b"\r\n\r\n",
                              capture_output=True, timeout=12)
    evidence = response.stderr.decode(errors="replace")
    (OUT / (name + ".log")).write_text(evidence)
    if expect == "success":
        lab.require(response.returncode == 0, "Strict certificate handshake failed; see " + name)
        lab.require("TLSv1.3" in evidence and "X25519MLKEM768" in evidence,
                    "Missing negotiated hybrid TLS evidence")
        lab.require(re.search(r"(?:Peer )?Signature type:\s*(?:ML-DSA-65|mldsa65)\b", evidence, re.I),
                    "Missing ML-DSA-65 CertificateVerify evidence")
        lab.require("Verification: OK" in evidence, "Certificate verification not established")
        lab.require(b"strict-pqc-certificate-proof" in response.stdout, "No authenticated application response")
    else:
        lab.require(response.returncode != 0, "Negative certificate test was accepted")
        lab.require(b"strict-pqc-certificate-proof" not in response.stdout, "Application data accepted in negative test")
        if expect == "handshake":
            lab.require("handshake failure" in evidence.lower(), "Unexpected negative-test failure")
        elif expect == "hostname":
            lab.require("hostname mismatch" in evidence.lower(), "Wrong reason for certificate rejection")
    return {"result": "PASS", "exit_code": response.returncode,
            "evidence": str(OUT / (name + ".log"))}


def main():
    OUT.mkdir(exist_ok=True)
    report = OUT / "results.json"
    state = {"status": "RUNNING", "scope": "Disposable loopback TLS certificate test only"}
    report.write_text(json.dumps(state, indent=2) + "\n")
    try:
        with tempfile.TemporaryDirectory(prefix="pqc-certificate-") as temporary:
            temp = Path(temporary)
            ca, cakey, leaf, leafkey, csr = [temp / name for name in (
                "ca.pem", "ca-key.pem", "server.pem", "server-key.pem", "server.csr")]
            command(["openssl", "req", "-x509", "-newkey", "ML-DSA-65", "-nodes",
                     "-keyout", cakey, "-out", ca, "-days", "2", "-subj", "/CN=Briar disposable PQC lab CA",
                     "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                     "-addext", "keyUsage=critical,keyCertSign,cRLSign"])
            command(["openssl", "req", "-new", "-newkey", "ML-DSA-65", "-nodes",
                     "-keyout", leafkey, "-out", csr, "-subj", "/CN=" + HOSTNAME,
                     "-addext", "subjectAltName=DNS:" + HOSTNAME,
                     "-addext", "basicConstraints=critical,CA:FALSE",
                     "-addext", "keyUsage=critical,digitalSignature",
                     "-addext", "extendedKeyUsage=serverAuth"])
            command(["openssl", "x509", "-req", "-in", csr, "-CA", ca, "-CAkey", cakey,
                     "-CAcreateserial", "-out", leaf, "-days", "2", "-copy_extensions", "copyall"])
            command(["openssl", "verify", "-CAfile", ca, "-verify_hostname", HOSTNAME,
                     "-purpose", "sslserver", str(leaf)])
            # Retain public certificates only. No private lab key is exported.
            shutil.copyfile(ca, OUT / "test-ca.pem")
            shutil.copyfile(leaf, OUT / "test-server.pem")
            web = temp / "web"
            web.mkdir()
            (web / "proof.txt").write_text("strict-pqc-certificate-proof\n")
            port = lab.unused_port()
            handle = lab.start(["openssl", "s_server", "-accept", f"127.0.0.1:{port}",
                                "-cert", leaf, "-key", leafkey, "-cert_chain", ca,
                                "-tls1_3", "-groups", lab.HYBRID, "-sigalgs", "mldsa65",
                                "-WWW", "-ign_eof"], b"ACCEPT", OUT / "server.log", cwd=web)
            try:
                tests = {"strict_pqc": probe(port, ca, "strict-pqc"),
                         "reject_classical_key_exchange": probe(port, ca, "reject-classical-group", groups="X25519", expect="handshake"),
                         "reject_classical_only_auth": probe(port, ca, "reject-classical-auth", sigalgs="ecdsa_secp256r1_sha256:rsa_pss_rsae_sha256", expect="handshake"),
                         "reject_wrong_hostname": probe(port, ca, "reject-wrong-hostname", hostname="wrong.example.invalid", expect="hostname")}
            finally:
                lab.stop(handle)
            sizes = {}
            for name, cert in (("ca", ca), ("leaf", leaf)):
                der = subprocess.run(["openssl", "x509", "-in", str(cert), "-outform", "DER"],
                                     capture_output=True, check=True, timeout=5).stdout
                sizes[name + "_der_bytes"] = len(der)
                sizes[name + "_sha256"] = hashlib.sha256(der).hexdigest()
            state = {"status": "PASS", "scope": "Host loopback TLS only; not MQTTS or Zephyr",
                     "candidate_remote_port": 8890, "hostname": HOSTNAME,
                     "tls_version": "TLSv1.3", "allowed_group": lab.HYBRID,
                     "allowed_tls_signature": "mldsa65", "ca_key_and_signature": "ML-DSA-65",
                     "server_key_and_signature": "ML-DSA-65", "certificate_sizes": sizes,
                     "leaf_profile": {"san": ["DNS:" + HOSTNAME], "eku": "serverAuth",
                                      "key_usage": "digitalSignature", "ca": False},
                     "tests": tests, "cleanup": "Listener stopped; all test private keys removed",
                     "limitations": ["ML-DSA-65 is a lab candidate, not an accepted production assurance profile",
                                     "Zephyr parsing/validation, RAM/stack and handshake latency are untested",
                                     "No deployment, public CA issuance, trust-store change or client-certificate requirement"]}
            report.write_text(json.dumps(state, indent=2) + "\n")
            print(json.dumps(state, indent=2))
    except BaseException as error:
        state.update(status="FAIL", error=str(error))
        report.write_text(json.dumps(state, indent=2) + "\n")
        raise


if __name__ == "__main__":
    main()
