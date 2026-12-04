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
    def test_artifact_contains_only_intended_static_files(self):
        self.assertEqual({p.name for p in (ROOT / 'site').iterdir()},
                         {'index.html', 'style.css', 'tests.js', 'dynamic-devices.svg',
                          'firmware-targets.json', 'installer.js', 'flasher.js'})
        self.assertFalse(any(p.is_symlink() for p in (ROOT / 'site').iterdir()))

    def test_assets_are_first_party_and_present(self):
        tags = Elements((ROOT / 'site/index.html').read_text()).tags
        for tag, attrs in tags:
            if tag in ('script', 'img', 'link'):
                path = attrs.get('src', attrs.get('href', ''))
                self.assertNotIn(':', path)
                self.assertTrue((ROOT / 'site' / path).is_file())
        scripts = [a for t, a in tags if t == 'script']
        self.assertEqual(len(scripts), 2)
        self.assertEqual(scripts[0]['src'], 'tests.js')
        self.assertEqual(scripts[1], {'type': 'module', 'src': 'flasher.js'})

    def test_only_intentionally_public_credentials_are_prefilled(self):
        html = (ROOT / 'site/index.html').read_text()
        inputs = {a['id']: a for t, a in Elements(html).tags if t == 'input'}
        self.assertEqual(inputs['username']['value'], 'pqc-demo')
        self.assertEqual(inputs['password']['value'], 'public-pqc-demo')
        self.assertIn('readonly', inputs['username'])
        self.assertIn('readonly', inputs['password'])
        self.assertIn('anyone can read or inject', html)
        self.assertIn('classical ECDSA', html)

    def test_native_bounded_transport_without_storage_or_adapter(self):
        script = (ROOT / 'site/tests.js').read_text()
        self.assertIn(':8892/mqtt', script)
        self.assertIn(':8091/health.json', script)
        self.assertIn('lab/browser/pqc-demo/', script)
        self.assertIn('crypto.randomUUID()', script)
        self.assertIn('10000', script)
        self.assertIn('packet(0x30', script)  # QoS0, RETAIN bit unset.
        for forbidden in ('localStorage', 'sessionStorage', 'document.cookie',
                          'setInterval', 'eval(', '/api/mqtt', "string('pqc-browser')"):
            self.assertNotIn(forbidden, script)


if __name__ == '__main__':
    unittest.main()
