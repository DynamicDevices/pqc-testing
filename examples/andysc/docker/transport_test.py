#!/usr/bin/env python3
"""Loopback-only HTTPS/MQTTS feasibility; disposable test credentials.

Host clients only, not a Zephyr networking test. No production config changes.
Assisted-by: Briar
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import selectors
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "build-transport"
HYBRID = "X25519MLKEM768"
GROUP_IDS = {HYBRID: 0x11ec, "X25519": 0x001d}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


class TLS:
    """TLS over MemoryBIO to observe only public ServerHello key-share IDs."""
    def __init__(self, port, ca, hostname="localhost", trust=True, address="127.0.0.1"):
        self.incoming, self.outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_3
        if trust:
            context.load_verify_locations(cafile=ca)
        self.tls = context.wrap_bio(self.incoming, self.outgoing, server_hostname=hostname)
        self.records, self.handshakes, self.groups = bytearray(), bytearray(), []
        self.net = socket.create_connection((address, port), timeout=5)
        self.net.settimeout(5)
        try:
            self.perform(self.tls.do_handshake)
            require(self.tls.version() == "TLSv1.3", "Wrong TLS version")
            self.evidence = {"tls_version": self.tls.version(), "cipher": self.tls.cipher()[0],
                             "server_hello_groups": self.groups,
                             "certificate_verified": True, "hostname_verified": hostname}
        except BaseException:
            self.net.close()
            raise

    def observe(self, data):
        self.records.extend(data)
        while len(self.records) >= 5:
            size = int.from_bytes(self.records[3:5], "big")
            if len(self.records) < 5 + size:
                break
            kind = self.records[0]
            content = bytes(self.records[5:5+size])
            del self.records[:5+size]
            if kind != 22:
                continue
            self.handshakes.extend(content)
            while len(self.handshakes) >= 4:
                n = int.from_bytes(self.handshakes[1:4], "big")
                if len(self.handshakes) < n + 4:
                    break
                message_type = self.handshakes[0]
                message = bytes(self.handshakes[4:n+4])
                del self.handshakes[:n+4]
                if message_type != 2:
                    continue
                # ServerHello: version, random, session ID, cipher, compression, extensions.
                require(len(message) >= 38, "Malformed ServerHello")
                pos = 35 + message[34] + 3
                require(pos + 2 <= len(message), "Malformed ServerHello extension length")
                end = pos + 2 + int.from_bytes(message[pos:pos+2], "big")
                pos += 2
                require(end == len(message), "Malformed ServerHello extensions")
                while pos < end:
                    require(pos + 4 <= end, "Short TLS extension")
                    tag, length = int.from_bytes(message[pos:pos+2], "big"), int.from_bytes(message[pos+2:pos+4], "big")
                    pos += 4
                    require(pos + length <= end, "Truncated TLS extension")
                    if tag == 51 and length > 2:  # final key_share, not HelloRetryRequest
                        self.groups.append(int.from_bytes(message[pos:pos+2], "big"))
                    pos += length

    def flush(self):
        while self.outgoing.pending:
            self.net.sendall(self.outgoing.read())

    def perform(self, operation):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                value = operation()
                self.flush()
                return value
            except ssl.SSLWantWriteError:
                self.flush()
            except ssl.SSLWantReadError:
                self.flush()
                data = self.net.recv(16384)
                if data:
                    self.observe(data)
                    self.incoming.write(data)
                else:
                    self.incoming.write_eof()
        raise TimeoutError("TLS operation exceeded its test deadline")

    def write(self, data):
        while data:
            n = self.perform(lambda: self.tls.write(data))
            data = data[n:]

    def read(self, n=16384):
        return self.perform(lambda: self.tls.read(n))

    def exact(self, n):
        data = bytearray()
        while len(data) < n:
            part = self.read(n-len(data))
            require(part, "Unexpected application EOF")
            data.extend(part)
        return bytes(data)

    def close(self):
        self.net.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def group_check(client, group):
    require(client.groups == [GROUP_IDS[group]], "Negotiated key-share group differs from test profile")
    client.evidence["group"] = group
    return client.evidence


def http_get(spec, name):
    with TLS(spec["https"], spec["ca"]) as client:
        evidence = group_check(client, spec["group"])
        client.write(f"GET /{name} HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode())
        response = bytearray()
        while True:
            part = client.read()
            if not part:
                break
            response.extend(part)
        header, separator, body = bytes(response).partition(b"\r\n\r\n")
        require(separator and header.split(b"\r\n", 1)[0].split()[1] == b"200", "HTTP response was not 200")
        return body, evidence


def varint(n):
    out = bytearray()
    while True:
        digit, n = n % 128, n // 128
        out.append(digit | (0x80 if n else 0))
        if not n:
            return bytes(out)


def string(value):
    value = value.encode() if isinstance(value, str) else value
    return len(value).to_bytes(2, "big") + value


def send(client, tag, body):
    client.write(bytes([tag]) + varint(len(body)) + body)


def packet(client):
    tag = client.exact(1)[0]
    size, shift = 0, 0
    for _ in range(4):
        digit = client.exact(1)[0]
        size += (digit & 127) << shift
        if digit < 128:
            require(size <= 65536, "MQTT packet exceeds test limit")
            return tag, client.exact(size)
        shift += 7
    raise RuntimeError("Invalid MQTT remaining length")


def mqtt_connect(client, spec, suffix, password=None):
    # MQTT v5, clean start, username/password, keepalive 30s, no CONNECT properties.
    body = string("MQTT") + b"\x05\xc2\x00\x1e\x00"
    body += string("pqc-" + suffix) + string(spec["username"]) + string(password if password is not None else spec["password"])
    send(client, 0x10, body)
    tag, reply = packet(client)
    require(tag == 0x20 and len(reply) >= 3, "Missing MQTT CONNACK")
    return reply[1]


def mqtt_test(spec):
    topic, message = "lab/pqc/data", bytes(range(256)) * 16
    with TLS(spec["mqtt"], spec["ca"]) as subscriber, TLS(spec["mqtt"], spec["ca"]) as publisher:
        evidence = [group_check(client, spec["group"]) for client in (subscriber, publisher)]
        require(mqtt_connect(subscriber, spec, "subscriber") == 0, "Subscriber CONNECT refused")
        require(mqtt_connect(publisher, spec, "publisher") == 0, "Publisher CONNECT refused")
        send(subscriber, 0x82, b"\x00\x01\x00" + string(topic) + b"\x01")
        tag, body = packet(subscriber)
        require(tag == 0x90 and body == b"\x00\x01\x00\x01", "QoS1 SUBSCRIBE not granted")
        send(publisher, 0x32, string(topic) + b"\x00\x02\x00" + message)
        tag, body = packet(publisher)
        require(tag == 0x40 and body[:2] == b"\x00\x02" and (len(body) == 2 or body[2] == 0), "Publisher PUBACK failed")
        tag, body = packet(subscriber)
        require(tag == 0x32, "Expected QoS1 delivery")
        n = int.from_bytes(body[:2], "big")
        require(body[2:2+n] == topic.encode(), "Wrong topic delivered")
        identifier, properties = body[2+n:4+n], body[4+n]
        require(properties == 0 and body[5+n:] == message, "MQTT payload/properties differ")
        send(subscriber, 0x40, identifier)
        send(publisher, 0x32, string("forbidden/pqc") + b"\x00\x03\x00" + b"denied")
        tag, body = packet(publisher)
        require(tag == 0x40 and body[:3] == b"\x00\x03\x87", "Unauthorised publish was not rejected")
        send(publisher, 0xe0, b"")
        send(subscriber, 0xe0, b"")
    with TLS(spec["mqtt"], spec["ca"]) as wrong:
        evidence.append(group_check(wrong, spec["group"]))
        reason = mqtt_connect(wrong, spec, "bad-password", password="deliberately-invalid")
        require(reason in (0x86, 0x87), "Invalid credentials were not refused")
    return {"mqtt_version": "5", "qos": 1, "payload_bytes": len(message),
            "delivery": "PASS", "topic_acl_rejection": "PASS",
            "bad_credentials_rejection": "PASS", "connections": evidence}


def negative_handshake(port, spec, failure):
    try:
        with TLS(port, spec["ca"], hostname="wrong.example.invalid" if failure == "hostname" else "localhost",
                 trust=failure != "unknown-ca"):
            pass
    except ssl.SSLCertVerificationError as error:
        allowed = {"hostname": (62,), "unknown-ca": (19, 20, 21), "expired": (10,)}
        require(failure in allowed and error.verify_code in allowed[failure], "Unexpected certificate failure")
        return {"result": "PASS", "reason": error.verify_message, "verify_code": error.verify_code}
    except ssl.SSLError as error:
        require(failure == "classical-only" and "HANDSHAKE_FAILURE" in str(error), "Unexpected TLS error")
        return {"result": "PASS", "reason": "TLS handshake failure; no classical fallback"}
    raise RuntimeError("Negative TLS test unexpectedly connected")


def worker(spec):
    # OPENSSL_CONF was set before this interpreter imported ssl.
    result = {"openssl": ssl.OPENSSL_VERSION, "profile": spec["mode"]}
    protocols = ("https", "mqtt") if spec.get("mqtt") else ("https",)
    if spec["mode"] == "positive":
        image, first = http_get(spec, "firmware.bin")
        signature, second = http_get(spec, "firmware.sig")
        require(hashlib.sha256(image).hexdigest() == spec["firmware_sha256"], "Downloaded firmware differs")
        require(hashlib.sha256(signature).hexdigest() == spec["signature_sha256"], "Downloaded signature differs")
        output = Path(spec["download_dir"])
        output.mkdir(exist_ok=True)
        (output / "firmware.bin").write_bytes(image)
        (output / "firmware.sig").write_bytes(signature)
        verified = subprocess.run([str(ROOT / "build-host/firmware_crypto"), "verify",
                                   str(output / "firmware.bin"), spec["trusted_public_key"],
                                   str(output / "firmware.sig")], capture_output=True, timeout=10)
        require(verified.returncode == 0, "Downloaded artifact signature rejected")
        changed, third = http_get(spec, "tampered.bin")
        (output / "tampered.bin").write_bytes(changed)
        rejected = subprocess.run([str(ROOT / "build-host/firmware_crypto"), "verify",
                                   str(output / "tampered.bin"), spec["trusted_public_key"],
                                   str(output / "firmware.sig")], capture_output=True, timeout=10)
        require(rejected.returncode == 1, "Tampered artifact was not cryptographically rejected")
        result["https"] = {"firmware_bytes": len(image), "firmware_sha256": spec["firmware_sha256"],
                           "signature_verified": "PASS", "tampered_artifact_rejected": "PASS",
                           "connections": [first, second, third]}
        if spec.get("mqtt"):
            result["mqtt"] = mqtt_test(spec)
    elif spec["mode"] == "certificate-failures":
        result["checks"] = {protocol: {kind: negative_handshake(spec[protocol], spec, kind)
                                      for kind in ("hostname", "unknown-ca")}
                            for protocol in protocols}
    else:
        failure = spec["mode"]
        result["checks"] = {protocol: negative_handshake(spec[protocol], spec, failure)
                            for protocol in protocols}
    return result


def command(args, log):
    with log.open("a") as output:
        subprocess.run([str(x) for x in args], stdout=output, stderr=subprocess.STDOUT,
                       check=True, timeout=15)


def unused_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start(args, marker, log, **kwargs):
    process = subprocess.Popen([str(x) for x in args], stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kwargs)
    data = bytearray()
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if not selector.select(max(0, deadline - time.monotonic())):
                    break
                part = os.read(process.stdout.fileno(), 4096)
                if not part:
                    break
                data.extend(part)
                if marker in data:
                    return process, data, log
        raise RuntimeError("Listener startup failed; see " + str(log))
    except BaseException:
        stop((process, data, log))
        raise


def stop(handle):
    process, initial, log = handle
    process.terminate()
    try:
        rest, _ = process.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        rest, _ = process.communicate(timeout=3)
    log.write_bytes(initial + rest)


def openssl_profile(path, group):
    path.write_text("openssl_conf = init\n[init]\nssl_conf = config\n[config]\n"
                    "system_default = defaults\n[defaults]\nMinProtocol = TLSv1.3\n"
                    "MaxProtocol = TLSv1.3\nGroups = " + group + "\n")


def run_worker(spec, profile):
    env = dict(os.environ, OPENSSL_CONF=str(profile))
    result = subprocess.run([sys.executable, __file__, "worker"], input=json.dumps(spec),
                            capture_output=True, text=True, env=env, timeout=30)
    log = OUT / (spec["label"] + ".json")
    if result.returncode:
        log.write_text(result.stdout + result.stderr)
        raise RuntimeError("Client test failed; see " + str(log))
    evidence = json.loads(result.stdout)
    log.write_text(json.dumps(evidence, indent=2) + "\n")
    print(spec["label"] + ": PASS", flush=True)
    return evidence


def main():
    https_only = sys.argv[1:] == ["--https-only"]
    OUT.mkdir(exist_ok=True)
    report = OUT / "results.json"
    result = {"status": "RUNNING", "scope": "Host loopback only; not Zephyr or hardware"}
    report.write_text(json.dumps(result, indent=2) + "\n")
    try:
        firmware = ROOT / "build-firmware"
        signed = json.loads((firmware / "results.json").read_text())
        require(signed["status"] == "PASS", "Firmware prerequisite has not passed")
        require(hashlib.sha256((firmware / "firmware.bin").read_bytes()).hexdigest() == signed["firmware_sha256"], "Firmware prerequisite changed")
        require(hashlib.sha256((firmware / "openssl.sig").read_bytes()).hexdigest() == signed["openssl_signature_sha256"], "Signature prerequisite changed")
        with tempfile.TemporaryDirectory(prefix="pqc-transport-") as temporary:
            temp = Path(temporary)
            web = temp / "web"
            web.mkdir()
            for source, name in (("firmware.bin", "firmware.bin"), ("openssl.sig", "firmware.sig"),
                                 ("tampered-firmware.bin", "tampered.bin")):
                shutil.copyfile(firmware / source, web / name)
            setup = OUT / "setup.log"
            ca, cakey, key, csr = [temp / name for name in ("ca.pem", "ca-key.pem", "server-key.pem", "server.csr")]
            command(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                     "-nodes", "-keyout", cakey, "-out", ca, "-days", "2", "-subj", "/CN=PQC disposable lab CA",
                     "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign"], setup)
            command(["openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                     "-nodes", "-keyout", key, "-out", csr, "-subj", "/CN=localhost",
                     "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"], setup)
            certificates = {}
            for name in ("valid", "expired"):
                cert = temp / (name + ".pem")
                args = ["openssl", "x509", "-req", "-in", csr, "-CA", ca, "-CAkey", cakey,
                        "-CAcreateserial", "-copy_extensions", "copyall", "-out", cert]
                if name == "valid":
                    args += ["-days", "2"]
                else:
                    now = datetime.now(timezone.utc)
                    args += ["-not_before", (now-timedelta(days=2)).strftime("%Y%m%d%H%M%SZ"),
                             "-not_after", (now-timedelta(days=1)).strftime("%Y%m%d%H%M%SZ")]
                command(args, setup)
                certificates[name] = cert
            password = secrets.token_urlsafe(24) if not https_only else ""
            password_file, acl = temp / "passwords", temp / "acl"
            if not https_only:
                password_file.write_text("pqc-test:" + password + "\n")
                password_file.chmod(0o600)
                command(["mosquitto_passwd", "-U", password_file], setup)
                acl.write_text("user pqc-test\ntopic readwrite lab/#\n")
            profiles = {}
            for name, group in (("hybrid", HYBRID), ("classical", "X25519")):
                profiles[name] = temp / (name + ".cnf")
                openssl_profile(profiles[name], group)
            tests = {}
            for name, group, cert_name in (("hybrid", HYBRID, "valid"),
                                            ("classical", "X25519", "valid"),
                                            ("expired", HYBRID, "expired")):
                handles = []
                try:
                    https, mqtt = unused_port(), unused_port()
                    while mqtt == https:
                        mqtt = unused_port()
                    handles.append(start(["openssl", "s_server", "-accept", f"127.0.0.1:{https}",
                                          "-cert", certificates[cert_name], "-key", key, "-groups", group,
                                          "-tls1_3", "-WWW", "-http_server_binmode", "-ign_eof"],
                                         b"ACCEPT", OUT / (name + "-https-server.log"), cwd=web))
                    if not https_only:
                        broker = temp / (name + "-mosquitto.conf")
                        broker.write_text(f"listener {mqtt} 127.0.0.1\nallow_anonymous false\n"
                                          f"password_file {password_file}\nacl_file {acl}\n"
                                          f"certfile {certificates[cert_name]}\nkeyfile {key}\n"
                                          f"cafile {ca}\ntls_version tlsv1.3\npersistence false\nlog_type all\n")
                        env = dict(os.environ, OPENSSL_CONF=str(profiles["classical" if name == "classical" else "hybrid"]))
                        handles.append(start(["mosquitto", "-c", broker, "-v"], b" running", OUT / (name + "-mqtt-server.log"), env=env))
                    base = {"https": https, "mqtt": None if https_only else mqtt, "ca": str(ca), "username": "pqc-test",
                            "password": password, "firmware_sha256": signed["firmware_sha256"],
                            "signature_sha256": signed["openssl_signature_sha256"],
                            "trusted_public_key": str(firmware / "openssl-public.raw")}
                    if name in ("hybrid", "classical"):
                        spec = dict(base, mode="positive", label=name + "-positive", group=group,
                                    download_dir=str(OUT / (name + "-downloads")))
                        tests[spec["label"]] = run_worker(spec, profiles[name])
                    modes = {"hybrid": ("certificate-failures",), "classical": ("classical-only",), "expired": ("expired",)}[name]
                    for mode in modes:
                        spec = dict(base, mode=mode, label=name + "-" + mode, group=HYBRID)
                        tests[spec["label"]] = run_worker(spec, profiles["hybrid"])
                finally:
                    for handle in reversed(handles):
                        stop(handle)
            result = {"status": "PARTIAL" if https_only else "PASS", "scope": "Host loopback only; not Zephyr or hardware",
                      "profile": "TLS 1.3 hybrid X25519MLKEM768; classical ECDSA test certificates",
                      "tests": tests, "firmware_sha256": signed["firmware_sha256"],
                      "cleanup": "All lab listeners stopped; disposable private keys/credentials removed",
                      "mqtt_status": "NOT RUN: --https-only selected" if https_only else "PASS",
                      "not_tested": ["Zephyr TLS/socket integration or on-device networking",
                                     "Production HTTP/MQTT acceptance, mTLS or PQC certificates",
                                     "Session resumption, energy, concurrent workloads, full plan coverage"]}
            report.write_text(json.dumps(result, indent=2) + "\n")
            print("Local transport feasibility: " + result["status"] + "; " + str(report), flush=True)
    except BaseException as error:
        result.update(status="FAIL", error=str(error))
        report.write_text(json.dumps(result, indent=2) + "\n")
        raise


if __name__ == "__main__":
    if sys.argv[1:] == ["worker"]:
        print(json.dumps(worker(json.load(sys.stdin))))
    else:
        main()

