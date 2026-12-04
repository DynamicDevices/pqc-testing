"""Offline browser-profile verdict and coverage tests. Assisted-by: Briar."""
import argparse
import subprocess
import unittest
from unittest.mock import patch

import browser_test
import server_test


class BrowserProfileTests(unittest.TestCase):
    def test_ecdsa_is_explicit_and_does_not_weaken_the_strict_default(self):
        evidence = ('Protocol version: TLSv1.3\nVerification: OK\n'
                    'Negotiated TLS1.3 group: X25519MLKEM768\n'
                    'Signature type: ecdsa_secp256r1_sha256\n')
        result = subprocess.CompletedProcess(['openssl'], 0, stdout=evidence, stderr='')
        self.assertIn('ecdsa', server_test.handshake_result(result, True, 'ecdsa_secp256r1_sha256'))
        with self.assertRaises(RuntimeError):
            server_test.handshake_result(result, True)
        self.assertEqual(server_test.SIGNATURE, 'mldsa65')

    def test_demo_test_plan_is_separate_and_retains_negative_controls(self):
        options = argparse.Namespace(https_port=8091, wss_port=8892)
        suite = browser_test.BrowserSuite(options, browser_test.DEMO_PASSWORD)
        with patch.object(suite, 'check') as check:
            suite.run()
        names = [c.args[0] for c in check.call_args_list]
        self.assertEqual(len(names), 17)
        self.assertIn('WSS public demo round trip', names)
        self.assertIn('WSS reject publish to private browser topics', names)
        self.assertIn('WSS reject publish to system topics', names)
        self.assertFalse(any('classical signature' in x for x in names))
        for protocol in ('HTTPS', 'WSS'):
            self.assertIn(protocol + ' reject classical group', names)
            self.assertIn(protocol + ' reject TLS1.2', names)
            self.assertIn(protocol + ' reject untrusted CA', names)
            self.assertIn(protocol + ' reject wrong name', names)

    def test_round_trip_uses_only_demo_topic_prefix(self):
        suite = browser_test.BrowserSuite(argparse.Namespace(https_port=8091, wss_port=8892),
                                         browser_test.DEMO_PASSWORD)
        def check(name, meaning, action):
            if name == 'WSS public demo round trip':
                action()
        with patch.object(suite, 'check', side_effect=check), patch.object(suite, 'mqtt_exchange') as exchange:
            suite.run()
        exchange.assert_called_once_with(8892, 'lab/browser/pqc-demo/')
