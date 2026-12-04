# SPDX-License-Identifier: MIT
"""Host-side parser/guard tests, NOT an ESP8266 firmware build or device run."""
import ctypes
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("esp8266_images", ROOT / "ci/esp8266_images.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class HTTPParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise RuntimeError("Host C compiler required for native parser tests; not a firmware build")
        cls.temp = tempfile.TemporaryDirectory()
        lib = Path(cls.temp.name) / "response.so"
        subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC",
                        str(ROOT / "firmware/esp8266/main/response.c"), "-o", str(lib)], check=True)
        cls.library = ctypes.CDLL(str(lib))
        cls.parse = cls.library.pqc_http_headers
        cls.parse.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
        cls.parse.restype = ctypes.c_int

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def check(self, data):
        length = ctypes.c_size_t()
        return self.parse(data, len(data), ctypes.byref(length)), length.value

    def test_fragmented_headers(self):
        header = b"HTTP/1.1 200 OK\r\nContent-Length: 2665\r\n\r\n"
        for end in range(len(header)):
            self.assertEqual(self.check(header[:end])[0], 0)
        self.assertEqual(self.check(header), (len(header), 2665))

    def test_http10_and_case_insensitive_length(self):
        header = b"HTTP/1.0 200 OK\r\ncontent-length:\t3 \r\n\r\n"
        self.assertEqual(self.check(header), (len(header), 3))

    def test_reject_bad_status_framing_and_lengths(self):
        for line in (b"", b"Content-Length: 0\r\n", b"Content-Length: -1\r\n",
                     b"Content-Length: 65537\r\n", b"Content-Length: 1junk\r\n",
                     b"Content-Length: 1\r\nContent-Length: 1\r\n",
                     b"Content-Length: 1\r\nTransfer-Encoding: chunked\r\n",
                     b" Content-Length: 1\r\n"):
            with self.subTest(line=line):
                self.assertEqual(self.check(b"HTTP/1.1 200 OK\r\n" + line + b"\r\n")[0], -1)
        self.assertEqual(self.check(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 1\r\n\r\n")[0], -1)

    def test_header_limit(self):
        self.assertEqual(self.check(b"a" * 4096)[0], -1)


class BuildGuardTests(unittest.TestCase):
    def test_component_selects_portable_c_without_architecture_assembly(self):
        # Evaluate the real adapter with synthetic filenames; no compilation.
        with tempfile.TemporaryDirectory() as directory:
            component = Path(directory)
            files = ('upstream/src/ssl.c', 'upstream/src/bio.c',
                     'upstream/wolfcrypt/src/sha512.c', 'upstream/wolfcrypt/src/sha3.c',
                     'upstream/wolfcrypt/src/wc_mlkem.c', 'upstream/wolfcrypt/src/misc.c',
                     'upstream/wolfcrypt/src/evp.c', 'upstream/wolfcrypt/src/sha512_asm.S',
                     'upstream/wolfcrypt/src/armv8-sha512-asm.S',
                     'upstream/wolfcrypt/src/assembly_only.S')
            for name in files:
                path = component / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            adapter = ROOT / 'firmware/esp8266/components/wolfssl/component.mk'
            makefile = (f'COMPONENT_PATH := {component}\ninclude {adapter}\n'
                        'ifndef COMPONENT_OBJS\n$(error Explicit portable objects required)\nendif\n'
                        # The pinned SDK applies COMPONENT_OBJEXCLUDE afterwards.
                        "show:\n\t@printf '%s\\n' $(filter-out $(COMPONENT_OBJEXCLUDE),$(COMPONENT_OBJS))\n")
            result = subprocess.run(['make', '--no-print-directory', '-f', '-', 'show'],
                                    input=makefile, text=True, capture_output=True, check=True)
            self.assertEqual(set(result.stdout.split()), {
                'upstream/src/ssl.o', 'upstream/wolfcrypt/src/sha512.o',
                'upstream/wolfcrypt/src/sha3.o', 'upstream/wolfcrypt/src/wc_mlkem.o'})

    def test_mlkem_profile_enables_both_shake_primitives(self):
        # Inspect the real preprocessed configuration, not a copied macro list.
        # Host preprocessing only; this does not build ESP8266 firmware.
        result = subprocess.run(
            ["cc", "-E", "-dM", "-include",
             str(ROOT / "firmware/esp8266/components/wolfssl/include/user_settings.h"), "-"],
            input="", text=True, capture_output=True, check=True)
        defines = {line.split()[1] for line in result.stdout.splitlines()
                   if line.startswith("#define ")}
        for required in ("WOLFSSL_SHA3", "WOLFSSL_SHAKE128", "WOLFSSL_SHAKE256",
                         "WOLFSSL_HAVE_MLKEM", "WOLFSSL_PQC_HYBRIDS", "WOLFSSL_TLS13"):
            self.assertIn(required, defines)
        self.assertNotIn("WOLFSSL_MLKEM_NO_DECAPSULATE", defines)

    def test_workstation_cannot_enter_either_build_path(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(builder, "command") as command:
            for entry in (builder.build, builder.container_build):
                with self.assertRaises(RuntimeError):
                    entry()
            command.assert_not_called()

    def test_archive_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "bad.tgz"
            with tarfile.open(archive, "w:gz") as dest:
                item = tarfile.TarInfo("xtensa-lx106-elf/../../outside")
                item.size = 1
                dest.addfile(item, io.BytesIO(b"x"))
            with mock.patch.object(builder, "TOOLCHAIN_SHA256", builder.digest(archive)):
                with self.assertRaisesRegex(RuntimeError, "Unsafe"):
                    builder.unpack_toolchain(archive, root)
            self.assertFalse((root.parent / "outside").exists())

    def test_pins_are_exact(self):
        for revision in (builder.SDK, builder.WOLFSSL):
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
        self.assertRegex(builder.TOOLCHAIN_SHA256, r"^[0-9a-f]{64}$")

    def test_archive_rejects_external_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "bad.tgz"
            with tarfile.open(archive, "w:gz") as dest:
                item = tarfile.TarInfo("xtensa-lx106-elf/lib/outside")
                item.type = tarfile.SYMTYPE
                item.linkname = "/tmp"
                dest.addfile(item)
            with mock.patch.object(builder, "TOOLCHAIN_SHA256", builder.digest(archive)):
                with self.assertRaisesRegex(RuntimeError, "Unsafe"):
                    builder.unpack_toolchain(archive, root)


if __name__ == "__main__":
    unittest.main()
