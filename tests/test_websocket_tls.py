# SPDX-License-Identifier: MIT
"""Synthetic RFC6455 fixtures; no live-server claims. Assisted-by: Briar."""
import base64
import hashlib
import unittest
from unittest.mock import patch

from websocket_tls import GUID, LIMIT, WebSocketTLS, masked_frame, upgrade_response


class Wire:
    def __init__(self, value):
        self.value = bytearray(value)
        self.writes = []

    def exact(self, count):
        if len(self.value) < count:
            raise OSError("Synthetic EOF")
        value = bytes(self.value[:count])
        del self.value[:count]
        return value

    def write(self, data):
        self.writes.append(data)


def client(wire):
    value = WebSocketTLS.__new__(WebSocketTLS)
    value.transport = Wire(wire)
    value.pending, value.fragment = bytearray(), None
    value.controls, value.fragment_count = 0, 0
    return value


def frame(payload, opcode=2, final=True):
    size = len(payload)
    length = bytes([size]) if size < 126 else b"\x7e" + size.to_bytes(2, "big") if size < 65536 else b"\x7f" + size.to_bytes(8, "big")
    return bytes([(128 if final else 0) | opcode]) + length + payload


class UpgradeTests(unittest.TestCase):
    def test_tls_observation_is_preserved(self):
        wire = Wire(b"")
        wire.tls, wire.groups, wire.evidence = object(), [0x11ec], {"certificate_verified": True}
        def request(data):
            key = data.decode().split("Sec-WebSocket-Key: ")[1].split("\r\n")[0]
            wire.value.extend(self.response(key))
        wire.write = request
        with patch("websocket_tls.TLS", return_value=wire):
            value = WebSocketTLS(8891, "synthetic-ca")
        self.assertIs(value.evidence, wire.evidence)
        self.assertEqual(value.groups, [0x11ec])

    def response(self, key):
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        return (f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: keep-alive, Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\nSec-WebSocket-Protocol: mqtt\r\n\r\n").encode()

    def test_valid_upgrade(self):
        upgrade_response(self.response("synthetic"), "synthetic")

    def test_invalid_accept(self):
        with self.assertRaises(RuntimeError):
            upgrade_response(self.response("one"), "two")

    def test_bad_upgrade_fields(self):
        for before, after in ((b"101 Switching", b"200 Switching"), (b"websocket", b"other"),
                              (b"keep-alive, Upgrade", b"keep-alive"), (b"Protocol: mqtt", b"Protocol: other")):
            with self.subTest(field=before), self.assertRaises(RuntimeError):
                upgrade_response(self.response("key").replace(before, after), "key")

    def test_duplicate_and_unrequested_headers(self):
        for header in (b"Upgrade: websocket\r\n", b"Sec-WebSocket-Extensions: permessage-deflate\r\n"):
            with self.assertRaises(RuntimeError):
                upgrade_response(self.response("key")[:-2] + header + b"\r\n", "key")


class FrameTests(unittest.TestCase):
    def test_client_masks_all_payload_sizes(self):
        for size in (1, 125, 126, 65535, 65536):
            payload = bytes(range(256)) * (size // 256) + bytes(range(size % 256))
            with patch("websocket_tls.secrets.token_bytes", return_value=b"mask"):
                result = masked_frame(2, payload)
            offset = 2 if size < 126 else 4 if size < 65536 else 10
            self.assertTrue(result[1] & 128)
            self.assertEqual(bytes(value ^ b"mask"[i % 4] for i, value in enumerate(result[offset+4:])), payload)

    def test_oversize_payload_is_rejected(self):
        with self.assertRaises(RuntimeError):
            masked_frame(2, b"x" * (LIMIT + 1))

    def test_packet_split_across_messages(self):
        value = client(frame(b"ab") + frame(b"cd"))
        self.assertEqual(value.exact(3), b"abc")
        self.assertEqual(value.exact(1), b"d")

    def test_multiple_reads_one_message(self):
        value = client(frame(b"abcd"))
        self.assertEqual(value.exact(1) + value.exact(3), b"abcd")

    def test_continuations_and_interleaved_ping(self):
        value = client(frame(b"ab", final=False) + frame(b"ping", opcode=9) + frame(b"cd", opcode=0))
        self.assertEqual(value.exact(4), b"abcd")
        self.assertEqual(value.transport.writes[0][0], 0x8a)

    def test_extended_payload(self):
        self.assertEqual(client(frame(b"x" * 126)).exact(126), b"x" * 126)

    def test_masked_server_rsv_text_and_unknown_opcode(self):
        for wire in (b"\x82\x81xxxxz", b"\xc2\x01z", frame(b"z", opcode=1), frame(b"z", opcode=3)):
            with self.assertRaises(RuntimeError):
                client(wire).exact(1)

    def test_nonminimal_and_oversize_lengths(self):
        for wire in (b"\x82\x7e\x00\x01x", b"\x82\x7f" + (125).to_bytes(8, "big"),
                     b"\x82\x7f" + (LIMIT + 1).to_bytes(8, "big")):
            with self.assertRaises(RuntimeError):
                client(wire).exact(1)

    def test_invalid_fragment_sequence(self):
        for wire in (frame(b"x", opcode=0), frame(b"x", final=False) + frame(b"x")):
            with self.assertRaises(RuntimeError):
                client(wire).exact(1)

    def test_control_frames_are_bounded(self):
        for wire in (frame(b"ping", opcode=9, final=False), frame(b"x" * 126, opcode=9),
                     frame(b"", opcode=10) * 17):
            with self.assertRaises(RuntimeError):
                client(wire).exact(1)

    def test_fragment_count_and_total_size_are_bounded(self):
        for wire in (frame(b"", final=False) + frame(b"", opcode=0, final=False) * 65,
                     frame(b"x" * 40000, final=False) + frame(b"x" * 40000, opcode=0)):
            with self.assertRaises(RuntimeError):
                client(wire).exact(1)

    def test_close_is_not_success(self):
        with self.assertRaises(OSError):
            client(frame(b"", opcode=8)).exact(1)

    def test_truncated_frame_is_error(self):
        with self.assertRaises(OSError):
            client(b"\x82\x03x").exact(1)


if __name__ == "__main__":
    unittest.main()
