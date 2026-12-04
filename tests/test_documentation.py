"""Offline documentation links and safe CLI help. Assisted-by: Briar.

No live requests, firmware builds, secret files or hardware are accessed.
SPDX-License-Identifier: MIT
"""
from pathlib import Path
import re
import subprocess
import sys
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class DocumentationTests(unittest.TestCase):
    def test_relative_markdown_file_links(self):
        sources = [ROOT / name for name in
                   ('README.md', 'CONTRIBUTING.md', 'THIRD_PARTY.md')]
        sources += list((ROOT / 'docs').rglob('*.md'))
        sources += list((ROOT / 'examples').rglob('*.md'))
        for source in sources:
            text = re.sub(r'```.*?```', '', source.read_text(), flags=re.S)
            for match in re.finditer(r'\]\(([^\s)]+)(?:\s+[^)]*)?\)', text):
                href = match[1]
                url = urlsplit(href)
                if url.scheme or url.netloc or not url.path:
                    continue
                with self.subTest(source=str(source.relative_to(ROOT)), link=href):
                    self.assertFalse(url.path.startswith('/'),
                                     'Use portable relative documentation links')
                    target = (source.parent / unquote(url.path)).resolve()
                    self.assertTrue(target.is_relative_to(ROOT))
                    self.assertTrue(target.exists(), f'Missing target: {href}')

    def test_safe_entry_point_help(self):
        # These entry points parse --help before any network/setup operation.
        # Other experiment scripts are deliberately NOT executed with --help.
        cases = [
            (['protocol_tests.py', '--help'], '--password-file'),
            (['protocol_tests.py', '--comparison-ecdsa', '--help'], '--wss-port'),
            (['server_test.py', '--help'], '--https-port'),
            (['simulator_test.py', '--help'], '--password-file'),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, *args], cwd=ROOT,
                                        capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, result.stdout)


if __name__ == '__main__':
    unittest.main()
