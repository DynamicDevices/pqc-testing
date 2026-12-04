#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fixed lab suites over a private systemd socket. Assisted-by: Briar.

No request parameter selects targets, credentials, commands, or tests.
See docs/live-suite.md for evidence boundaries and deployment controls.
"""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

HOST = 'mqtt.dynamicdevices.co.uk'
ORIGINS = frozenset(('https://dynamicdevices.github.io', f'https://{HOST}:8090'))
MAX_RESULT = 262144
DEADLINE = 180
COOLDOWN = 60
SOURCE = ('Lab server loopback, with public hostname and certificate verification. '
          'Not the visitor browser and not an external network-path test.')


def run_suites(config):
    from server_test import Suite
    if ssl.OPENSSL_VERSION_INFO[:2] < (3, 5):
        raise ValueError('Python requires OpenSSL 3.5+')
    password = Path(config['password_file']).read_text().rstrip('\r\n')
    if not password or any(c in password for c in ('\r', '\n', '\0')):
        raise ValueError('Invalid private credential')
    common = dict(host=HOST, connect_address='127.0.0.1', openssl='/usr/bin/openssl')
    strict = Suite(SimpleNamespace(**common, https_port=8090, mqtt_port=8890,
                   wss_port=8891, username='pqc-test', cafile=config['ca_file']), password)
    profiles = []
    for label, suite, authentication in (
            ('Strict HTTPQ / MQTTQ / WSS', strict, 'ML-DSA-65 private lab CA'),):
        rows = suite.run()
        profiles.append(dict(name=label, authentication=authentication, tests=rows,
                             endpoints=suite.endpoints))
    result = dict(schema=2, observed_at=datetime.now(timezone.utc).isoformat(),
                  source=SOURCE, target=HOST, profiles=profiles,
                  python_tls=ssl.OPENSSL_VERSION,
                  openssl_cli=subprocess.check_output(['/usr/bin/openssl', 'version'],
                                                      text=True, timeout=5).strip())
    encoded = json.dumps(result, separators=(',', ':'))
    # Defence in depth: no credential may escape even if a future probe echoes it.
    if password in encoded or json.dumps(password)[1:-1] in encoded or len(encoded.encode()) > MAX_RESULT:
        raise ValueError('Unsafe result')
    return result


def validate_result(value):
    if not isinstance(value, dict) or value.get('schema') != 2 or value.get('target') != HOST:
        raise ValueError('Unexpected worker result')
    profiles = value.get('profiles')
    if not isinstance(profiles, list) or len(profiles) != 1:
        raise ValueError('Missing profiles')
    # Fail closed if complete suite counts change; update this and its tests together.
    for profile, count in zip(profiles, (25,)):
        if not isinstance(profile, dict):
            raise ValueError('Invalid profile')
        rows = profile.get('tests')
        if not isinstance(rows, list) or len(rows) != count:
            raise ValueError('Incomplete suite')
        for row in rows:
            if (not isinstance(row, dict) or row.get('status') not in ('PASS', 'FAIL', 'ERROR')
                    or not all(isinstance(row.get(k), str) for k in ('test', 'meaning', 'observed'))
                    or not isinstance(row.get('milliseconds'), (int, float))):
                raise ValueError('Invalid test row')
    return value


def worker(config_path):
    process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                               '--config', str(config_path), '--worker'],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              start_new_session=True, close_fds=True)
    try:
        stdout, _ = process.communicate(timeout=DEADLINE)
    except BaseException:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        raise
    if process.returncode or len(stdout) > MAX_RESULT:
        raise ValueError('Worker unavailable')
    return validate_result(json.loads(stdout))


class App:
    def __init__(self, config_path):
        self.config_path = config_path
        self.lock = threading.Lock()
        self.last_started = float('-inf')

    def run(self):
        if not self.lock.acquire(blocking=False):
            return 429, {'error': 'A suite is already running. Try again later.'}
        try:
            if time.monotonic() - self.last_started < COOLDOWN:
                return 429, {'error': 'Global test cooldown. Try again in 60 seconds.'}
            self.last_started = time.monotonic()
            try:
                return 200, worker(self.config_path)
            except subprocess.TimeoutExpired:
                return 504, {'error': 'Suite exceeded its 180-second deadline. No result is a pass.'}
            except (OSError, ValueError, subprocess.SubprocessError):
                return 503, {'error': 'Suite unavailable. No result is a pass.'}
        finally:
            self.lock.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def log_message(self, *_):
        pass  # No bodies, private credentials, arbitrary paths or process logs.

    def reply(self, status, value):
        body = json.dumps(value, separators=(',', ':')).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        origin = self.headers.get('Origin')
        if origin in ORIGINS:
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Vary', 'Origin')
        if status == 429:
            self.send_header('Retry-After', '60')
        if self.command == 'OPTIONS' and status == 204:
            self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        if status != 204:
            self.wfile.write(body)

    def permitted(self):
        if self.path != '/api/tests':
            self.reply(404, {'error': 'Unknown route'})
            return False
        origins = self.headers.get_all('Origin', [])
        if len(origins) != 1 or origins[0] not in ORIGINS:
            self.reply(403, {'error': 'Exact allowed Origin required; not user authentication'})
            return False
        return True

    def do_OPTIONS(self):
        if not self.permitted():
            return
        if (self.headers.get('Access-Control-Request-Method') != 'POST' or
                self.headers.get('Access-Control-Request-Headers', '').lower() != 'content-type'):
            return self.reply(403, {'error': 'Unsupported preflight'})
        self.reply(204, {})

    def do_GET(self):
        self.reply(405, {'error': 'Use POST with an empty JSON object'})

    def do_POST(self):
        if not self.permitted():
            return
        lengths = self.headers.get_all('Content-Length', [])
        if (self.headers.get_all('Transfer-Encoding') or len(lengths) != 1 or
                len(self.headers.get_all('Content-Type', [])) != 1 or
                self.headers.get_content_type() != 'application/json'):
            return self.reply(415, {'error': 'Bounded JSON required'})
        try:
            size = int(lengths[0])
            if size < 2 or size > 16:
                return self.reply(413, {'error': 'Body must be an empty JSON object'})
            # A literal empty object, allowing only JSON whitespace: no duplicate keys or inputs.
            if self.rfile.read(size).strip(b' \t\r\n') != b'{}':
                return self.reply(400, {'error': 'No test parameters accepted'})
        except (ValueError, OSError):
            return self.reply(400, {'error': 'Invalid request'})
        status, value = self.server.app.run()
        self.reply(status, value)


class UnixServer(ThreadingHTTPServer):
    address_family = socket.AF_UNIX
    daemon_threads = True

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        return connection, address


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--worker', action='store_true')
    args = parser.parse_args(argv)
    if args.worker:
        print(json.dumps(run_suites(json.loads(args.config.read_text())), separators=(',', ':')))
        return
    if os.environ.get('LISTEN_PID') != str(os.getpid()) or os.environ.get('LISTEN_FDS') != '1':
        parser.error('Serve only through the dedicated systemd Unix socket')
    server = UnixServer('/run/pqc-test-api.sock', Handler, bind_and_activate=False)
    server.socket.close()
    server.socket = socket.socket(fileno=3)
    server.server_name, server.server_port = 'localhost', 0
    server.app = App(args.config)
    server.serve_forever()


if __name__ == '__main__':
    main()
