#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""D1 mini build-only experiment, restricted to the existing DD runner.

No flashing, credentials in images, local compilation fallback or success claim
from an ELF alone. Native host parser tests are separate from firmware builds.
Assisted-by: Briar
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import ci_runner

SDK = "89a3f254b63819035f65d9c5dcdae8864f1a6a8a"
WOLFSSL = "3c5eead44904df64e6a5a1f4ebdce377d35a849a"
TOOLCHAIN_URL = "https://dl.espressif.com/dl/xtensa-lx106-elf-gcc8_4_0-esp-2020r3-linux-amd64.tar.gz"
TOOLCHAIN_SHA256 = "0a1804b5e2231c6db8b72af6bc2a0f9a5b6994cfba29956d412651109f13fe7e"
PROJECT = ROOT / "firmware/esp8266"


def command(args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def digest(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _old_digest(source)


def _old_digest(source):
    result = hashlib.sha256()
    for block in iter(lambda: source.read(1024 * 1024), b""):
        result.update(block)
    return result.hexdigest()


def checkout(cache, name, url, commit):
    dest = cache / name
    if not dest.exists():
        dest.mkdir()
        command(["git", "init", "-q", dest])
        command(["git", "-C", dest, "remote", "add", "origin", url])
        command(["git", "-C", dest, "fetch", "--depth", "1", "origin", commit])
        command(["git", "-C", dest, "checkout", "--detach", "FETCH_HEAD"])
    head = subprocess.check_output(["git", "-C", str(dest), "rev-parse", "HEAD"], text=True).strip()
    dirty = subprocess.check_output(["git", "-C", str(dest), "status", "--porcelain", "--untracked-files=no"], text=True)
    if head != commit or dirty or dest.is_symlink():
        raise RuntimeError("Dependency cache drift: " + name)
    return dest


def unpack_toolchain(archive, cache):
    """Reject traversal/link payloads even after verifying the upstream digest."""
    if digest(archive) != TOOLCHAIN_SHA256:
        raise RuntimeError("Toolchain checksum mismatch")
    with tarfile.open(archive, "r:gz") as source:
        members = source.getmembers()
        for item in members:
            path = Path(item.name)
            if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != "xtensa-lx106-elf":
                raise RuntimeError("Unsafe toolchain archive path")
            if not (item.isfile() or item.isdir() or item.issym() or item.islnk()):
                raise RuntimeError("Unsupported toolchain archive member")
            if item.issym() or item.islnk():
                link = Path(item.linkname)
                target = path.parent / link if item.issym() else link
                resolved = (cache / target).resolve()
                if link.is_absolute() or not str(resolved).startswith(str((cache / "xtensa-lx106-elf").resolve()) + os.sep):
                    raise RuntimeError("Unsafe toolchain archive link")
        source.extractall(cache, members=members)


def container_build():
    # Independent authenticated binding inside the container too; do not make
    # a command-line switch or environment marker a local-build bypass.
    ci_runner.main("d1mini-build")
    os.environ.pop("GH_TOKEN", None)
    cache = Path("/cache")
    sdk = checkout(cache, "sdk-" + SDK, "https://github.com/espressif/ESP8266_RTOS_SDK.git", SDK)
    command(["git", "-C", sdk, "submodule", "update", "--init", "--recursive",
             "components/json/cJSON", "components/lwip/lwip", "components/mbedtls/mbedtls"])
    wolf = checkout(cache, "wolfssl-" + WOLFSSL, "https://github.com/wolfSSL/wolfssl.git", WOLFSSL)
    archive = cache / (TOOLCHAIN_SHA256 + ".tar.gz")
    if not archive.exists():
        urllib.request.urlretrieve(TOOLCHAIN_URL, archive)
    # Extract the verified archive afresh rather than trusting mutable cached
    # compiler executables. Docker's package layer remains reusable.
    tools = PROJECT / "build-tools"
    if tools.exists():
        raise RuntimeError("Expected a fresh isolated build-tools directory")
    tools.mkdir()
    unpack_toolchain(archive, tools)
    upstream = PROJECT / "components/wolfssl/upstream"
    if upstream.exists() or upstream.is_symlink():
        raise RuntimeError("Refuse an existing wolfSSL component link")
    upstream.symlink_to(wolf, target_is_directory=True)
    os.environ["IDF_PATH"] = str(sdk)
    os.environ["PYTHON"] = sys.executable
    os.environ["PATH"] = str(tools / "xtensa-lx106-elf/bin") + os.pathsep + os.environ["PATH"]
    command(["make", "defconfig"], cwd=PROJECT)
    command(["make", "-j2", "all"], cwd=PROJECT)
    elf = PROJECT / "build/d1mini_hybrid_https.elf"
    command(["xtensa-lx106-elf-size", elf])
    config = (PROJECT / "sdkconfig").read_text()
    if "CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y" not in config:
        raise RuntimeError("Wrong flash layout for the selected D1 mini")
    result = {
        "target": "LOLIN D1 mini ESP8266EX 4MB", "sdk": SDK, "wolfssl": WOLFSSL,
        "toolchain_sha256": TOOLCHAIN_SHA256,
        "source_commit": os.environ["PQC_SOURCE_COMMIT"], "elf_sha256": digest(elf),
        "build_only": True, "physical_execution": False,
        "peak_ram_stack_watchdog_and_tls_interop": "UNTESTED",
    }
    (PROJECT / "build/build-evidence.json").write_text(json.dumps(result, indent=2) + "\n")


def build():
    ci_runner.main("d1mini-build")
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if not shutil.which("docker"):
        raise RuntimeError("Existing runner Docker unavailable; no host install or fallback")
    dockerfile = ROOT / "ci/esp8266.Dockerfile"
    image = "pqc-d1mini-builder:" + digest(dockerfile)[:20]
    # Persistent runner-local Docker layers and download cache, not remote
    # cache archives. Only repository-owned trusted jobs may use this cache.
    cache = Path(os.environ["RUNNER_WORKSPACE"]).parent / ".pqc-esp8266-cache"
    cache.mkdir(mode=0o700, exist_ok=True)
    if cache.is_symlink() or cache.stat().st_uid != os.getuid() or cache.stat().st_mode & 0o022:
        raise RuntimeError("Untrusted runner-local cache owner/path")
    command(["docker", "build", "--file", dockerfile, "--tag", image, ROOT / "ci"])
    args = ["docker", "run", "--rm", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--user", f"{os.getuid()}:{os.getgid()}", "--env", "HOME=/tmp",
            "--env", "PQC_SOURCE_COMMIT=" + source,
            "--volume", str(ROOT) + ":/work", "--volume", str(cache) + ":/cache"]
    for name in ("GH_TOKEN", "GITHUB_ACTIONS", "GITHUB_REPOSITORY", "GITHUB_RUN_ID", "RUNNER_NAME"):
        args += ["--env", name]
    command(args + [image, "python3", "/work/ci/esp8266_images.py", "container"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "container"))
    args = parser.parse_args()
    (build if args.action == "build" else container_build)()
