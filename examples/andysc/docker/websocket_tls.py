#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bounded RFC6455 binary transport for MQTT lab tests. Assisted-by: Briar.

TLS/CA/name verification and the public ServerHello observer are shared with
the raw MQTT tests. SHA-1 below is required by the WebSocket Upgrade protocol;
it is not used as a certificate signature or security-policy selection.
"""
import base64
import hashlib
import secrets

from transport_test import TLS, require

LIMIT = 65536
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def upgrade_response(response, key):
    head = response.decode("ascii").split("\r\n")
    require(head[0].startswith("HTTP/1.1 101 "), "WebSocket Upgrade did not return HTTP101")
    headers = {}
    for line in head[1:]:
        if not line:
            continue
        name, separator, value = line.partition(":")
        require(bool(separator), "Malformed WebSocket Upgrade header")
        name = name.lower().strip()
        require(name not in headers, "Duplicate WebSocket Upgrade header")
        headers[name] = value.strip()
    expected = base64.b64encode(hashlib.sha1((key + GUID).encode("ascii")).digest()).decode("ascii")
    require(headers.get("sec-websocket-accept") == expected, "Invalid WebSocket accept proof")
    require(headers.get("upgrade", "").lower() == "websocket", "Missing WebSocket Upgrade")
    require("upgrade" in [token.strip().lower() for token in headers.get("connection", "").split(",")],
            "Missing Upgrade connection token")
    require(headers.get("sec-websocket-protocol") == "mqtt", "MQTT WebSocket subprotocol not selected")
    require("sec-websocket-extensions" not in headers, "Unrequested WebSocket extension")


def masked_frame(opcode, payload):
    require(len(payload) <= LIMIT, "WebSocket payload exceeds lab limit")
    if opcode >= 8:
        require(len(payload) <= 125, "Oversize WebSocket control frame")
    n = len(payload)
    length = bytes([n | 128]) if n < 126 else b"\xfe" + n.to_bytes(2, "big") if n < 65536 else b"\xff" + n.to_bytes(8, "big")
    mask = secrets.token_bytes(4)
    return bytes([128 | opcode]) + length + mask + bytes(value ^ mask[i % 4] for i, value in enumerate(payload))


class WebSocketTLS:
    def __init__(self, port, ca, hostname="localhost", trust=True, address="127.0.0.1"):
        self.transport = TLS(port, ca, hostname=hostname, trust=trust, address=address)
        self.tls, self.groups = self.transport.tls, self.transport.groups
        self.evidence = self.transport.evidence
        self.pending = bytearray()
        self.fragment = None
        self.controls = 0
        self.fragment_count = 0
        try:
            key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
            request = (f"GET /mqtt HTTP/1.1\r\nHost: {hostname}:{port}\r\nUpgrade: websocket\r\n"
                       f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                       "Sec-WebSocket-Protocol: mqtt\r\n\r\n")
            self.transport.write(request.encode("ascii"))
            response = bytearray()
            while not response.endswith(b"\r\n\r\n"):
                require(len(response) < 8192, "WebSocket Upgrade headers exceed lab limit")
                response.extend(self.transport.exact(1))
            upgrade_response(bytes(response), key)
        except BaseException:
            self.transport.close()
            raise

    def write(self, payload):
        self.transport.write(masked_frame(2, payload))

    def next_message(self):
        while True:
            first, second = self.transport.exact(2)
            final, opcode, length = bool(first & 128), first & 15, second & 127
            require(not (first & 112), "Unexpected WebSocket RSV bits")
            require(not (second & 128), "Server WebSocket frames must be unmasked")
            if length == 126:
                length = int.from_bytes(self.transport.exact(2), "big")
                require(length >= 126, "Non-minimal WebSocket length")
            elif length == 127:
                length = int.from_bytes(self.transport.exact(8), "big")
                require(length >= 65536, "Non-minimal WebSocket length")
            require(length <= LIMIT, "WebSocket frame exceeds lab limit")
            if opcode >= 8:
                require(final and length <= 125, "Invalid WebSocket control frame")
            payload = self.transport.exact(length)
            if opcode >= 8:
                self.controls += 1
                require(self.controls <= 16, "Excess WebSocket control frames")
                if opcode == 9:
                    self.transport.write(masked_frame(10, payload))
                    continue
                if opcode == 10:
                    continue
                if opcode == 8:
                    raise OSError("WebSocket closed before expected MQTT data")
                raise RuntimeError("Unknown WebSocket control opcode")
            require(opcode in (0, 2), "Only binary MQTT WebSocket messages are allowed")
            if opcode == 2:
                require(self.fragment is None, "Interrupted fragmented WebSocket message")
                self.fragment = bytearray()
                self.fragment_count = 0
            else:
                require(self.fragment is not None, "Unexpected WebSocket continuation")
            self.fragment.extend(payload)
            self.fragment_count += 1
            require(self.fragment_count <= 64, "Excess WebSocket fragments")
            require(len(self.fragment) <= LIMIT, "WebSocket message exceeds lab limit")
            if final:
                result, self.fragment = bytes(self.fragment), None
                self.controls = 0
                require(bool(result), "Empty MQTT WebSocket message")
                return result

    def exact(self, count):
        require(0 <= count <= LIMIT, "MQTT read exceeds lab limit")
        while len(self.pending) < count:
            self.pending.extend(self.next_message())
            require(len(self.pending) <= 2 * LIMIT, "Buffered WebSocket data exceeds lab limit")
        value = bytes(self.pending[:count])
        del self.pending[:count]
        return value

    def close(self):
        self.transport.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

