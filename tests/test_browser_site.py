"""Offline public artifact checks: no browser, network or private credentials."""
from html.parser import HTMLParser
from pathlib import Path
import hashlib
import ssl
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
    def test_inventory_links_stay_on_the_technical_hub(self):
        html = (ROOT / 'site/index.html').read_text()
        links = [attrs.get('href', '') for tag, attrs in Elements(html).tags if tag == 'a']
        prefix = 'https://github.com/DynamicDevices/pqc-testing/'
        for path in ('docs/inventories.md', 'examples/andysc/boms/sbom.spdx.json',
                     'examples/andysc/boms/cbom.cdx.json',
                     'examples/andysc/boms/acceptance.json',
                     'examples/andysc/boms/build-provenance.json'):
            revision = 'main' if path.startswith('docs/') else 'b1c62db1f4f5a6cfec97540f33e2299f30d5927a'
            self.assertIn(prefix + 'blob/' + revision + '/' + path, links)
            self.assertTrue((ROOT / path).is_file())
        self.assertIn(prefix + 'releases/tag/andysc-pack-v2-20261204', links)
        self.assertIn('not a vulnerability-clearance or compliance certificate', html)
        for expected in ('id="inventory-coverage"', 'unsigned Zephyr ESP Simple Boot',
                         'Expected controls', 'Complete browser/OS SBOM',
                         'No deployment-bound SBOM/CBOM', 'not exhaustive binary discovery'):
            self.assertIn(expected, html)
        story = (ROOT / 'site/cheerlights/index.html').read_text()
        for name in ('sbom.spdx.json', 'cbom.cdx.json', 'id="inventories"'):
            self.assertNotIn(name, story)

    def test_device_connection_guide_and_public_ca(self):
        root = ROOT / 'site/cheerlights'
        guide = (root / 'connect.html').read_text()
        for expected in ('mqtt.dynamicdevices.co.uk', '8890', ':8891/mqtt',
                         'public-pqc-demo', 'mosquitto_sub', 'mosquitto_pub',
                         'lab-ca.pem', 'set_your_leds', 'No classical fallback',
                         'not the worldwide CheerLights', 'ERR_CERT_AUTHORITY_INVALID'):
            self.assertIn(expected, guide)
        html = (root / 'index.html').read_text()
        self.assertIn('href="connect.html"', html)
        self.assertIn('secure lab connection check', html)
        self.assertIn('href="connect.html#trust-the-ca"', html)
        self.assertIn('href="connect.html#quick-browser-test"', html)
        self.assertIn('id="quick-browser-test"', guide)
        self.assertIn('91:E4:6A:C6:A9:0B:D5:88:6B:52:9A:1C:CD:58:FE:18:98:61:67:3E:55:4B:6D:AE:5F:50:B5:21:01:29:AF:C7', guide)
        self.assertIn('manual certificate exception, not proof', guide)
        self.assertIn('id="trust-the-ca"', guide)
        self.assertIn('trusted authority for websites', guide)
        self.assertIn('browser may remember a certificate exception', html)
        self.assertEqual(html.split('<aside class="browser-note">')[1].split('</aside>')[0].count('<li>'), 3)
        pem = (root / 'lab-ca.pem').read_text()
        self.assertEqual(pem.count('BEGIN CERTIFICATE'), 1)
        self.assertNotIn('PRIVATE KEY', pem)
        fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()
        self.assertEqual(fingerprint, '47cc03a8484c4a5d0f4a7726bfd9a658d00afcac4887e478a541cbfb467447f6')
        self.assertIn(':'.join(fingerprint[i:i+2].upper() for i in range(0, 64, 2)), guide)
        for tag, attrs in Elements(guide).tags:
            if tag in ('img', 'script', 'link'):
                path = attrs.get('src', attrs.get('href', ''))
                self.assertNotIn(':', path)
                self.assertTrue((root / path).is_file())

    def test_cheerlights_story_artwork_and_local_assets(self):
        root = ROOT / 'site/cheerlights'
        html = (root / 'index.html').read_text()
        for expected in ('AndySC', 'Hans Scharler', 'Post-Quantum Crypto', 'public demo login', 'worldwide', 'five minutes'):
            self.assertIn(expected, html)
        # Keep the story approachable; put exact crypto settings in the client
        # disclosure rather than silently misrepresenting the firmware profile.
        self.assertNotIn('X25519MLKEM768', html.split('aria-labelledby="firmware-title"')[0])
        self.assertIn('<summary>What the experimental connection checks</summary>', html)
        for tag, attrs in Elements(html).tags:
            if tag in ('script', 'img', 'link'):
                path = attrs.get('src', attrs.get('href', ''))
                self.assertNotIn(':', path)
                self.assertTrue((root / path).is_file())
        self.assertIn('CC BY-SA', (ROOT / 'THIRD_PARTY.md').read_text())
        self.assertGreater((root / 'andy-stanford-clark.webp').stat().st_size, 1000)

    def test_cheerlights_uses_its_own_responsive_hero_before_intro(self):
        root = ROOT / 'site/cheerlights'
        html = (root / 'index.html').read_text()
        hero = next(a for t, a in Elements(html).tags
                    if t == 'img' and a.get('src') == 'cheerlightsq-hero.webp')
        self.assertEqual((hero['width'], hero['height']), ('1672', '941'))
        self.assertEqual(hero['fetchpriority'], 'high')
        self.assertIn('CheerLightsQ', hero['alt'])
        self.assertLess(html.index('class="pqc-hero"'), html.index('<h1>'))
        self.assertIn('not a security certification', html)
        raw = (root / hero['src']).read_bytes()
        self.assertEqual((raw[:4], raw[8:12]), (b'RIFF', b'WEBP'))
        self.assertIn('cheerlightsq-hero.webp', (ROOT / 'THIRD_PARTY.md').read_text())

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
                          'firmware-targets.json', 'installer.js', 'flasher.js', 'cheerlightsq-setup.js',
                          'suite.js', 'suite.css', 'cheerlights', 'pqc-hero.webp', 'ssh', 'downloads'})
        self.assertFalse(any(p.is_symlink() for p in (ROOT / 'site').iterdir()))

    def test_ssh_page_links_and_honest_download_status(self):
        root = ROOT / 'site'
        page = root / 'ssh/index.html'
        html = page.read_text()
        self.assertIn('href="ssh/"', (root / 'index.html').read_text())
        self.assertEqual({p.name for p in page.parent.iterdir()}, {'index.html'})
        self.assertEqual({p.name for p in (root / 'downloads').iterdir()},
                         {'dd-pqc-ssh-mac-client-v8-public.zip',
                          'dd-pqc-ssh-mac-client-v8-public.zip.sha256',
                          'dd-pqc-ssh-mac-client-v9-public.zip',
                          'dd-pqc-ssh-mac-client-v9-public.zip.sha256'})
        for tag, attrs in Elements(html).tags:
            self.assertNotEqual(tag, 'script')
            target = attrs.get('href', attrs.get('src', ''))
            if target and not target.startswith(('https://', '#')):
                self.assertTrue((page.parent / target.split('#', 1)[0]).exists(), target)
        for expected in ('ssh, ssh-keygen and scp', 'No login keys are generated',
                         '12 recorded live SSH controls passed',
                         'No fresh native scp or Homebrew build',
                         'no host key or known_hosts file',
                         'server\'s SFTP subsystem', 'mlkem768x25519-sha256',
                         'ssh-mldsa-65', 'aes256-gcm@openssh.com'):
            self.assertIn(expected, html)

    def test_pqc_hero_is_local_responsive_and_not_a_certification_claim(self):
        html = (ROOT / 'site/index.html').read_text()
        hero = next(a for t, a in Elements(html).tags if t == 'img' and a.get('src') == 'pqc-hero.webp')
        self.assertEqual((hero['width'], hero['height']), ('1672', '941'))
        self.assertEqual(hero['fetchpriority'], 'high')
        self.assertIn('embedded board', hero['alt'])
        self.assertLess(html.index('class="pqc-hero"'), html.index('<h1>'))
        self.assertIn('AI-generated artwork, not a security certification', html)
        self.assertIn("artwork's WSQ", html)
        raw = (ROOT / 'site/pqc-hero.webp').read_bytes()
        self.assertEqual(raw[:4], b'RIFF')
        self.assertEqual(raw[8:12], b'WEBP')
        self.assertIn('.pqc-hero img{display:block;width:100%;height:auto;', (ROOT / 'site/style.css').read_text())

    def test_certificate_note_precedes_tests_and_preserves_trust_distinction(self):
        html = (ROOT / 'site/index.html').read_text()
        self.assertLess(html.index('class="certificate-note"'), html.index('id="run-suite"'))
        for expected in ('Before testing: accept the lab certificate',
                         'cheerlights/connect.html#quick-browser-test',
                         'cheerlights/connect.html#trust-the-ca',
                         'independently confirm its fingerprint',
                         'not proof of normal CA-validated browser compatibility',
                         'Never accept a mismatched certificate',
                         'exception may not cover the separate WSS connection',
                         'JavaScript cannot distinguish those trust choices'):
            self.assertIn(expected, html)
        self.assertIn('id="firmware-matrix"', html)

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

    def test_only_the_deliberately_public_demo_login_is_prefilled(self):
        html = (ROOT / 'site/index.html').read_text()
        inputs = {a['id']: a for t, a in Elements(html).tags if t == 'input'}
        self.assertEqual(inputs['username']['value'], 'pqc-demo')
        self.assertEqual(inputs['password']['value'], 'public-pqc-demo')
        self.assertEqual(inputs['password']['type'], 'password')
        self.assertIn('deliberately public and topic-restricted', html)
        self.assertIn('Anyone can read or inject demo messages', html)
        self.assertIn('ML-DSA-65', html)

    def test_inventory_table_has_spacing_alignment_and_keyboard_scroll(self):
        html = (ROOT / 'site/index.html').read_text()
        self.assertIn('tabindex="0" role="region" aria-label="Inventory and test coverage;', html)
        css = (ROOT / 'site/suite.css').read_text()
        for expected in ('#inventory-coverage table', 'min-width:44rem', 'table-layout:fixed',
                         'vertical-align:top', 'padding:.85rem 1rem',
                         '#inventory-coverage thead th', '#inventory-coverage tbody tr:nth-child(even)',
                         '#inventory-coverage .table-scroll:focus-visible'):
            self.assertIn(expected, css)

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
