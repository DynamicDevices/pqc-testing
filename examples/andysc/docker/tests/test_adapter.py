# SPDX-License-Identifier: MIT. Assisted-by: Briar. Offline tests.
import json
import unittest
from unittest.mock import patch
import adapter

class Controls(unittest.TestCase):
    def test_exact_colours(self):
        for colour in adapter.COLOURS:
            self.assertEqual(adapter.parse_colour(json.dumps({'colour':colour})),colour)
    def test_reject_arbitrary_fields_types_colours(self):
        for value in [None,[],{},'red',{'colour':1},{'colour':'RED'},{'colour':'#ff0000'},
                      {'colour':'__proto__'},{'colour':'red','topic':'other'},{'colour':['red']}]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                adapter.parse_colour(json.dumps(value))
    def test_per_client_rate_limit_and_expiry(self):
        limiter=adapter.RateLimit()
        with patch.object(adapter.time,'monotonic',return_value=100):
            self.assertTrue(all(limiter.allow('one') for _ in range(12)))
            self.assertFalse(limiter.allow('one'))
            self.assertTrue(limiter.allow('two'))
        with patch.object(adapter.time,'monotonic',return_value=161):
            self.assertTrue(limiter.allow('one'))
    def test_global_rate_and_memory_bound(self):
        limiter=adapter.RateLimit()
        with patch.object(adapter.time,'monotonic',return_value=100):
            for n in range(60):self.assertTrue(limiter.allow(str(n)))
            self.assertFalse(limiter.allow('next'))
            for n in range(1000):limiter.allow('client'+str(n))
            self.assertLessEqual(len(limiter.clients),256)
    def test_fixed_topic_and_no_request_credentials(self):
        import inspect
        source=inspect.getsource(adapter.publish)
        self.assertIn("string('cheerlights')",source)
        self.assertIn("group_check(client,'X25519MLKEM768')",source)
        self.assertEqual(list(inspect.signature(adapter.publish).parameters),['colour'])
    def test_puback_no_subscribers_is_success_not_delivery_proof(self):
        self.assertTrue(adapter.accepted_publication(0x40,b'\x00\x01'))
        self.assertTrue(adapter.accepted_publication(0x40,b'\x00\x01\x10\x00'))
        for reply in [b'',b'\x00\x02',b'\x00\x01\x80',b'\x00\x01\x87']:
            self.assertFalse(adapter.accepted_publication(0x40,reply))

if __name__=='__main__':unittest.main()
