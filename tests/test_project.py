"""Offline checks; no network connections or TLS handshake claims."""
import json
from pathlib import Path
import unittest

import transport_test

ROOT = Path(__file__).resolve().parents[1]


def server_hello(group=0x11ec):
    key_share = group.to_bytes(2, "big") + b"\x00\x01\x00"
    extension = b"\x00\x33" + len(key_share).to_bytes(2, "big") + key_share
    body = b"\x03\x03" + bytes(32) + b"\x00\x13\x02\x00"
    body += len(extension).to_bytes(2, "big") + extension
    message = b"\x02" + len(body).to_bytes(3, "big") + body
    return b"\x16\x03\x03" + len(message).to_bytes(2, "big") + message


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.observer = transport_test.TLS.__new__(transport_test.TLS)
        self.observer.records = bytearray()
        self.observer.handshakes = bytearray()
        self.observer.groups = []

    def test_hybrid_group(self):
        self.observer.observe(server_hello())
        self.assertEqual(self.observer.groups, [0x11ec])

    def test_classical_group_is_not_hybrid(self):
        self.observer.observe(server_hello(0x001d))
        self.assertEqual(self.observer.groups, [0x001d])
        self.assertNotIn(0x11ec, self.observer.groups)

    def test_fragmented_record(self):
        for value in server_hello():
            self.observer.observe(bytes([value]))
        self.assertEqual(self.observer.groups, [0x11ec])

    def test_incomplete_record_is_not_proof(self):
        self.observer.observe(server_hello()[:-1])
        self.assertEqual(self.observer.groups, [])

    def test_non_handshake_record_ignored(self):
        self.observer.observe(b"\x17" + server_hello()[1:])
        self.assertEqual(self.observer.groups, [])

    def test_bad_extensions_rejected(self):
        record = bytearray(server_hello())
        record[47] ^= 1
        with self.assertRaises(RuntimeError):
            self.observer.observe(record)


class ProjectTests(unittest.TestCase):
    def test_metadata(self):
        metadata = json.loads((ROOT / "repository-metadata.json").read_text())
        self.assertEqual(metadata["owner"], "DynamicDevices")
        self.assertEqual(metadata["name"], "pqc-testing")
        self.assertEqual(metadata["license"], "MIT")
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text())

    def test_no_private_machine_defaults_in_source(self):
        files = list(ROOT.glob("*.py")) + list(ROOT.glob("host/*.c")) + list(ROOT.glob("src/*.c"))
        for path in files:
            source = path.read_text()
            self.assertNotIn("/data_drive/", source, path.name)
            self.assertNotIn("/home/", source, path.name)


if __name__ == "__main__":
    unittest.main()
