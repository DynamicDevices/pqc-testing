# SPDX-License-Identifier: MIT
"""Synthetic API controls only; no live probe/credential/hardware access. Assisted-by: Briar."""
import copy
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

import lab_api


def result():
    row = dict(test='synthetic', meaning='fixture only', observed='controlled',
               status='PASS', milliseconds=1)
    return dict(schema=2, target=lab_api.HOST, profiles=[
        dict(name=name, tests=[dict(row) for _ in range(count)], endpoints={})
        for name, count in (('strict', 25),)])


class WorkerTests(unittest.TestCase):
    def test_requires_complete_both_suites(self):
        self.assertIsNotNone(lab_api.validate_result(result()))
        for change in ('missing', 'status', 'target', 'null', 'row'):
            value = copy.deepcopy(result())
            if change == 'missing': value['profiles'][0]['tests'].pop()
            if change == 'status': value['profiles'][0]['tests'][0]['status'] = 'SKIP'
            if change == 'target': value['target'] = 'arbitrary.invalid'
            if change == 'null': value['profiles'][0] = None
            if change == 'row': value['profiles'][0]['tests'][0] = None
            with self.subTest(change=change), self.assertRaises(ValueError):
                lab_api.validate_result(value)

    def test_one_run_global_cooldown_and_busy(self):
        app = lab_api.App(Path('/synthetic/config'))
        with patch.object(lab_api, 'worker', return_value=result()) as run:
            self.assertEqual(app.run()[0], 200)
            self.assertEqual(app.run()[0], 429)
            self.assertEqual(run.call_count, 1)
            app.lock.acquire()
            try: self.assertEqual(app.run()[0], 429)
            finally: app.lock.release()

    def test_error_and_deadline_are_not_successes(self):
        for error, status in ((ValueError('private detail'), 503),
                              (subprocess.TimeoutExpired('fixture', 1), 504)):
            with patch.object(lab_api, 'worker', side_effect=error):
                code, value = lab_api.App('/fixture').run()
                self.assertEqual(code, status)
                self.assertNotIn('private detail', json.dumps(value))

    def test_worker_deadline_kills_and_reaps_process_group(self):
        child = Mock(pid=123, returncode=0)
        child.communicate.side_effect = [subprocess.TimeoutExpired('fixture', 1), (b'', None)]
        with patch.object(lab_api.subprocess, 'Popen', return_value=child) as start, \
             patch.object(lab_api.os, 'killpg') as kill:
            with self.assertRaises(subprocess.TimeoutExpired): lab_api.worker('/fixture')
            self.assertTrue(start.call_args.kwargs['start_new_session'])
            self.assertTrue(start.call_args.kwargs['close_fds'])
            kill.assert_called_once_with(123, lab_api.signal.SIGKILL)
            self.assertEqual(child.communicate.call_count, 2)

    def test_no_public_listener_without_systemd_socket(self):
        with patch.dict(lab_api.os.environ, {}, clear=True), self.assertRaises(SystemExit):
            lab_api.main(['--config', '/fixture'])

    def test_run_calls_original_complete_suites_with_fixed_targets(self):
        with tempfile.TemporaryDirectory() as temporary:
            password = Path(temporary) / 'password'
            password.write_text('synthetic-fixture-credential-abcdefghijk')
            strict = Mock()
            strict.run.return_value = result()['profiles'][0]['tests']
            strict.endpoints = {}
            with patch('server_test.Suite', return_value=strict) as s, \
                 patch.object(lab_api.ssl, 'OPENSSL_VERSION_INFO', (3, 5)), \
                 patch.object(lab_api.subprocess, 'check_output', return_value='OpenSSL fixture'):
                value = lab_api.run_suites(dict(password_file=str(password), ca_file='/fixture/ca',
                                                public_ca_file='/fixture/public-ca'))
                self.assertEqual(len(value['profiles'][0]['tests']), 25)
                self.assertEqual(len(value['profiles']), 1)
                for factory in (s,):
                    options = factory.call_args.args[0]
                    self.assertEqual(options.connect_address, '127.0.0.1')
                    self.assertEqual(options.host, lab_api.HOST)
                self.assertEqual(s.call_args.args[0].wss_port, 8891)
                strict.run.assert_called_once_with()


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), lab_api.Handler)
        self.server.app = Mock()
        self.server.app.run.return_value = (200, result())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, method='POST', path='/api/tests', body='{}', headers=None):
        connection = HTTPConnection(*self.server.server_address, timeout=3)
        supplied = {'Origin': 'https://dynamicdevices.github.io', 'Content-Type': 'application/json'}
        supplied.update(headers or {})
        connection.request(method, path, body=body, headers=supplied)
        response = connection.getresponse()
        data = response.read()
        output = response.status, dict(response.getheaders()), data
        connection.close()
        return output

    def test_valid_response_exact_cors_and_no_store(self):
        status, headers, body = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(headers['Access-Control-Allow-Origin'], 'https://dynamicdevices.github.io')
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertEqual(json.loads(body)['schema'], 2)

    def test_rejects_targets_commands_wrong_origin_and_content_type(self):
        for body, headers, expected in (
            ('{"host":"x"}', {}, 400), ('{"cmd":"x"}', {}, 400),
            ('null', {}, 400), ('{}', {'Origin': 'https://hostile.invalid'}, 403),
            ('{}', {'Content-Type': 'text/plain'}, 415), ('x'*17, {}, 413),
            ('{}', {'Transfer-Encoding': 'chunked'}, 415)):
            with self.subTest(body=body, headers=headers):
                self.assertEqual(self.request(body=body, headers=headers)[0], expected)
        self.server.app.run.assert_not_called()

    def test_preflight_routes_and_methods(self):
        status, headers, _ = self.request('OPTIONS', body='', headers={
            'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'content-type'})
        self.assertEqual(status, 204)
        self.assertEqual(headers['Access-Control-Allow-Methods'], 'POST, OPTIONS')
        self.assertEqual(self.request(path='/api/tests?host=x')[0], 404)
        self.assertEqual(self.request(method='GET')[0], 405)
        self.server.app.run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
