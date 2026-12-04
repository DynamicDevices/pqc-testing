"""Offline public artifact checks: no browser, network or private credentials."""
from html.parser import HTMLParser
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Elements(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.tags = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class BrowserSiteTests(unittest.TestCase):
    def test_cheerlights_story_artwork_and_local_assets(self):
        root = ROOT / 'site/cheerlights'
        html = (root / 'index.html').read_text()
        for expected in ('AndySC', 'Hans Scharler', 'Post-Quantum Crypto', 'public demo login', 'worldwide', 'five minutes'):
            self.assertIn(expected, html)
        self.assertNotIn('X25519MLKEM768', html)
        for tag, attrs in Elements(html).tags:
            if tag in ('script', 'img', 'link'):
                path = attrs.get('src', attrs.get('href', ''))
                self.assertNotIn(':', path)
                self.assertTrue((root / path).is_file())
        self.assertIn('CC BY-SA', (ROOT / 'THIRD_PARTY.md').read_text())
        self.assertGreater((root / 'andy-stanford-clark.webp').stat().st_size, 1000)

    def test_strict_browser_compatibility_is_not_inferred_from_ecdsa(self):
        html = (ROOT / 'site/index.html').read_text()
        self.assertIn('No browser/version has yet been verified', html)
        self.assertIn('No classical fallback', html)
        self.assertIn('ML-DSA-65 certificate-chain/server authentication', html)
        self.assertIn('ECDSA-profile tests are not strict-PQC compatibility', html)
        for browser in ('Firefox', 'Chrome / Chromium', 'Microsoft Edge', 'Safari', 'Brave / Opera'):
            self.assertIn(browser, html)
        guide = (ROOT / 'docs/browser-compatibility.md').read_text()
        self.assertIn('4 December 2026', guide)
        self.assertIn('No browser/version has yet been', guide)
        self.assertIn('not browser compatibility tests', guide.replace('**', ''))

    def test_artifact_contains_only_intended_static_files(self):
        self.assertEqual({p.name for p in (ROOT / 'site').iterdir()},
                         {'index.html', 'style.css', 'tests.js', 'dynamic-devices.svg',
                          'firmware-targets.json', 'installer.js', 'flasher.js', 'suite.js', 'suite.css', 'cheerlights'})
        self.assertFalse(any(p.is_symlink() for p in (ROOT / 'site').iterdir()))

    def test_assets_are_first_party_and_present(self):
        tags = Elements((ROOT / 'site/index.html').read_text()).tags
        for tag, attrs in tags:
            if tag in ('script', 'img', 'link'):
                path = attrs.get('src', attrs.get('href', ''))
                self.assertNotIn(':', path)
                self.assertTrue((ROOT / 'site' / path).is_file())
        scripts = [a for t, a in tags if t == 'script']
        self.assertEqual(len(scripts), 3)
        self.assertEqual(scripts[0]['src'], 'tests.js')
        self.assertEqual(scripts[1]['src'], 'suite.js')
        self.assertEqual(scripts[2], {'type': 'module', 'src': 'flasher.js'})

    def test_strict_credentials_are_never_shipped(self):
        html = (ROOT / 'site/index.html').read_text()
        inputs = {a['id']: a for t, a in Elements(html).tags if t == 'input'}
        self.assertEqual(inputs['username']['value'], 'pqc-test')
        self.assertNotIn('value', inputs['password'])
        self.assertEqual(inputs['password']['type'], 'password')
        self.assertNotIn('public-pqc-demo', html)
        self.assertIn('ML-DSA-65', html)

    def test_native_bounded_transport_without_storage_or_adapter(self):
        script = (ROOT / 'site/tests.js').read_text()
        self.assertIn(':8891/mqtt', script)
        self.assertIn(':8090/', script)
        self.assertIn('lab/pqc-browser/', script)
        self.assertNotIn(':8892/', script)
        self.assertNotIn(':8091/', script)
        self.assertIn('crypto.randomUUID()', script)
        self.assertIn('10000', script)
        self.assertIn('packet(0x30', script)  # QoS0, RETAIN bit unset.
        for forbidden in ('localStorage', 'sessionStorage', 'document.cookie',
                          'setInterval', 'eval(', '/api/mqtt', "string('pqc-browser')"):
            self.assertNotIn(forbidden, script)


if __name__ == '__main__':
    unittest.main()
