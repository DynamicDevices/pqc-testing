# SPDX-License-Identifier: MIT
"""Native protocol tests; not target build or physical/PQC acceptance.
Assisted-by: Briar
"""
import ctypes
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        lib = Path(cls.temp.name) / "protocol.so"
        subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                        "-shared", "-fPIC", str(ROOT / "firmware/cheerlightsq/protocol.c"),
                        "-o", str(lib)], check=True)
        cls.lib = ctypes.CDLL(str(lib))
        cls.lib.cq_frame.argtypes = [ctypes.c_char_p, ctypes.c_size_t,
                                     ctypes.POINTER(ctypes.c_size_t)]
        cls.lib.cq_colour.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p]
        cls.lib.cq_connect.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p]
        cls.lib.cq_connect.restype = ctypes.c_size_t
        cls.lib.cq_subscribe.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint16]
        cls.lib.cq_subscribe.restype = ctypes.c_size_t
        cls.lib.cq_connack.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
        cls.lib.cq_suback.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint16]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def frame(self, packet):
        offset = ctypes.c_size_t()
        return self.lib.cq_frame(packet, len(packet), ctypes.byref(offset)), offset.value

    @staticmethod
    def publish(payload, topic=b"cheerlights", flags=0x30):
        body = len(topic).to_bytes(2, "big") + topic + payload
        return bytes([flags, len(body)]) + body

    def colour(self, packet):
        out = ctypes.create_string_buffer(17)
        result = self.lib.cq_colour(packet, len(packet), out)
        return result, out.value

    def test_fragmentation_and_coalescing(self):
        packet = self.publish(b"blue")
        for end in range(len(packet)):
            self.assertEqual(self.frame(packet[:end])[0], 0)
        self.assertEqual(self.frame(packet), (len(packet), 2))
        self.assertEqual(self.frame(packet * 2), (len(packet), 2))
        self.assertEqual(self.colour(packet * 2), (0, b""))

    def test_framing_limits(self):
        for data in (b"\x30\xff\xff\xff\x7f", b"\x30\x80\x00",
                     b"\x30\xff\x01", b"\x30\x80\x80\x80\x80"):
            self.assertEqual(self.frame(data)[0], -1)
        self.assertEqual(self.frame(b"\x30\xfd\x01" + b"a" * 253), (256, 3))

    def test_all_colours(self):
        for colour in b"red green blue cyan white oldlace magenta yellow orange pink purple".split():
            self.assertEqual(self.colour(self.publish(colour)), (1, colour))

    def test_reject_payload_topic_and_flags(self):
        for payload in (b"", b"Blue", b"blue\x00", b" blue", b"blue\n", b"\xff", b"x" * 17):
            self.assertEqual(self.colour(self.publish(payload)), (0, b""))
        for topic in (b"other", b"cheerlights/", b"Cheerlights", b"cheerlightx"):
            self.assertEqual(self.colour(self.publish(b"red", topic)), (0, b""))
        for flags in (0x31, 0x32, 0x34, 0x38, 0x20):
            self.assertEqual(self.colour(self.publish(b"red", flags=flags)), (0, b""))

    def test_connect_exact_public_identity(self):
        out = ctypes.create_string_buffer(256)
        n = self.lib.cq_connect(out, 256, b"cq-1234")
        body = (b"\x00\x04MQTT\x04\xc2\x00\x1e\x00\x07cq-1234"
                b"\x00\x08pqc-demo\x00\x0fpublic-pqc-demo")
        self.assertEqual(out.raw[:n], b"\x10" + bytes([len(body)]) + body)
        for client in (b"", b"x" * 33, b"a/b", b"a\n", b"\xff"):
            self.assertEqual(self.lib.cq_connect(out, 256, client), 0)
        self.assertEqual(self.lib.cq_connect(out, n - 1, b"cq-1234"), 0)

    def test_subscription_and_acknowledgements(self):
        out = ctypes.create_string_buffer(256)
        n = self.lib.cq_subscribe(out, 256, 257)
        self.assertEqual(out.raw[:n], b"\x82\x10\x01\x01\x00\x0bcheerlights\x00")
        self.assertEqual(self.lib.cq_subscribe(out, 17, 1), 0)
        self.assertEqual(self.lib.cq_subscribe(out, 256, 0), 0)
        self.assertEqual(self.lib.cq_connack(b"\x20\x02\x00\x00", 4), 1)
        for packet in (b"\x20\x02\x01\x00", b"\x20\x02\x00\x05", b"\x20\x02\x00"):
            self.assertEqual(self.lib.cq_connack(packet, len(packet)), 0)
        self.assertEqual(self.lib.cq_suback(b"\x90\x03\x01\x01\x00", 5, 257), 1)
        for packet in (b"\x90\x03\x01\x02\x00", b"\x90\x03\x01\x01\x80",
                       b"\x90\x03\x01\x01\x01"):
            self.assertEqual(self.lib.cq_suback(packet, len(packet), 257), 0)


if __name__ == "__main__":
    unittest.main()
