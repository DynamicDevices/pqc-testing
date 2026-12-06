# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Host tests of the exact colour mapping, not physical LED acceptance."""
import ctypes
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('cc'), 'Host C compiler unavailable')
class RGBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        library = Path(cls.temporary.name) / 'rgb.so'
        subprocess.run(['cc', '-shared', '-fPIC', '-std=c99', '-Wall', '-Wextra', '-Werror',
                        str(ROOT / 'firmware/cheerlightsq/rgb.c'), '-o', str(library)], check=True)
        cls.library = ctypes.CDLL(str(library))
        cls.library.cq_rgb.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint]
        cls.library.cq_rgb.restype = ctypes.c_int

    def test_exact_grb_colours_and_low_brightness(self):
        expected = {'red': (0, 16, 0), 'green': (8, 0, 0), 'blue': (0, 0, 16),
                    'cyan': (16, 0, 16), 'white': (16, 16, 16), 'oldlace': (15, 16, 14),
                    'magenta': (0, 16, 16), 'yellow': (16, 16, 0), 'orange': (10, 16, 0),
                    'pink': (12, 16, 13), 'purple': (0, 8, 8), 'off': (0, 0, 0)}
        for name, colour in expected.items():
            with self.subTest(name=name):
                output = (ctypes.c_uint8 * 3)()
                self.assertEqual(self.library.cq_rgb(name.encode(), output, 16), 1)
                self.assertEqual(tuple(output), colour)

    def test_invalid_input_fails_dark_and_cannot_raise_brightness(self):
        for name, brightness in ((b'RED', 16), (b'bad', 16), (None, 16), (b'red', 17), (b'white', 255)):
            output = (ctypes.c_uint8 * 3)(255, 255, 255)
            self.assertEqual(self.library.cq_rgb(name, output, brightness), 0)
            self.assertEqual(tuple(output), (0, 0, 0))
        self.assertEqual(self.library.cq_rgb(b'red', None, 16), 0)

    def test_zero_brightness_is_off(self):
        output = (ctypes.c_uint8 * 3)(255, 255, 255)
        self.assertEqual(self.library.cq_rgb(b'white', output, 0), 1)
        self.assertEqual(tuple(output), (0, 0, 0))

    def test_idf6_empty_copy_encoder_configuration_compiles(self):
        client = (ROOT / 'firmware/cheerlightsq/esp32/main/client.c').read_text()
        declaration = next(line.strip() for line in client.splitlines()
                           if 'rmt_copy_encoder_config_t encoder =' in line)
        # Host-only API-shape regression, not an ESP-IDF firmware build.
        source = ('typedef struct {} rmt_copy_encoder_config_t;\n'
                  'int main(void) { ' + declaration + ' (void)encoder; return 0; }\n')
        result = subprocess.run(['cc', '-x', 'c', '-std=gnu17', '-Wall', '-Wextra',
                                 '-Werror', '-fsyntax-only', '-'],
                                input=source, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        negative = subprocess.run(['cc', '-x', 'c', '-std=gnu17', '-Wall', '-Wextra',
                                   '-Werror', '-fsyntax-only', '-'],
                                  input=source.replace('= {};', '= {0};'),
                                  text=True, capture_output=True)
        self.assertNotEqual(negative.returncode, 0)
