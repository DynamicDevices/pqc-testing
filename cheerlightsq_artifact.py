# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Assemble an explicit ESP-IDF image candidate, never a Zephyr-shaped artifact.

Packaging is not licence clearance, hardware acceptance or publication authority.
The caller supplies reviewed distribution notices; no ambient files or secrets
are collected. This module neither cross-compiles nor writes to a device.
"""
import io
import hashlib
import json
import os
import posixpath
import re
from pathlib import Path
import struct
import zipfile

import firmware_inventory as inventory


OUTPUTS = {"bootloader.bin": "bootloader/bootloader.bin",
           "partition-table.bin": "partition_table/partition-table.bin",
           "firmware.bin": "cheerlightsq_client.bin",
           "firmware.elf": "cheerlightsq_client.elf",
           "firmware.map": "cheerlightsq_client.map",
           "compile_commands.json": "compile_commands.json"}
NOTICES = ("LICENSE", "THIRD_PARTY.md", "ESP-IDF-LICENSE", "ESP-PQC-LICENSE",
           "MBEDTLS-LICENSE", "TFPSA-LICENSE", "LIBOQS-LICENSE", "CJSON-LICENSE", "DEPENDENCY-NOTICES.zip")

# Reviewed upstream notice corpus from admitted run47453990259. A dependency or
# toolchain notice change requires review, not an environment-variable override.
REVIEWED_NOTICE_BUNDLE = "3fe69ab22520fc00d21c5802a23f58e0d9f18cc129dfde020ccecd88d446ce4e"
TARGETS = {
    "esp32": ("esp32-wroom-32", "ESP32", "esp-idf-esp32-v1"),
    "esp32s2": ("esp32s2_lolin_mini", "ESP32-S2", "esp-idf-esp32s2-v1"),
}
S2_LED = {"gpio": 33, "count": 1, "order": "GRB", "brightness": 16}


def configured_chip(config):
    lines = config.decode("utf-8").splitlines()
    matches = [chip for chip in TARGETS if f'CONFIG_IDF_TARGET="{chip}"' in lines]
    if len(matches) != 1:
        raise ValueError("Unknown target configuration; not the strict PQC client")
    return matches[0]


def distribution_clearance(files):
    """Apply this pinned build's notice/runtime review, not a generic licence scan.

    See docs/cheerlightsq-licences.md. This grants no source trust, publication
    authority or physical acceptance; those remain separate enforced gates.
    """
    if inventory.digest(files["DEPENDENCY-NOTICES.zip"]) != REVIEWED_NOTICE_BUNDLE:
        raise ValueError("Dependency notices differ from the reviewed corpus")
    lines = files["sdkconfig"].decode().splitlines()
    chip = configured_chip(files["sdkconfig"])
    if "CONFIG_LIBC_PICOLIBC=y" not in lines or "CONFIG_LIBC_NEWLIB=y" in lines:
        raise ValueError("Unreviewed target C runtime")
    link_map = files["firmware.map"].decode()
    for library in ("libc.a", "libm.a", "libgcc.a", "libstdc++.a"):
        paths = re.findall(r"[^\s()]+/" + re.escape(library) + r"(?=[(\s]|$)", link_map)
        paths = [posixpath.normpath(path) for path in paths]
        if (not paths and library != "libstdc++.a") or any(not p.startswith("/opt/esp/tools/xtensa-esp-elf/esp-15.2.0_20251204/") or
                            "/picolibc/" not in p or f"/{chip}/no-rtti/" not in p for p in paths):
            raise ValueError("Unreviewed target runtime linkage: " + library)
    commands = json.loads(files["compile_commands.json"])
    if not isinstance(commands, list) or not commands:
        raise ValueError("Missing eligible-compilation evidence")
    for entry in commands:
        if not isinstance(entry, dict) or not isinstance(entry.get("file"), str):
            raise ValueError("Malformed compilation evidence")
        command, arguments = entry.get("command", ""), entry.get("arguments", [])
        if (not isinstance(command, str) or not isinstance(arguments, list) or
                not all(isinstance(arg, str) for arg in arguments) or not (command or arguments)):
            raise ValueError("Malformed compilation evidence")
        if "-fplugin" in command + " " + " ".join(arguments):
            raise ValueError("Unreviewed compiler plugin")
        if any(part in entry["file"] for part in ("/test/", "/tests/", "GeneratePicolibcCrossFile")):
            raise ValueError("Unreviewed test/build-helper source in target")
    return {"policy": "cheerlightsq-picolibc-notices-v1", "runtime": f"picolibc-{chip}-no-rtti",
            "notice_bundle_sha256": REVIEWED_NOTICE_BUNDLE,
            "sdkconfig_sha256": inventory.digest(files["sdkconfig"]),
            "link_map_sha256": inventory.digest(files["firmware.map"]),
            "compile_commands_sha256": inventory.digest(files["compile_commands.json"])}


def check_partition_table(raw, app_bytes):
    """Check the actual IDF table against this client's fixed development layout.

    Encoding: pinned ESP-IDF components/partition_table/gen_esp32part.py.
    Its MD5 record detects corruption, not authenticity; source/hash trust is
    checked separately. No OTA, encrypted partitions or provisioning here.
    """
    expected = ((b'\xaa\x50', 1, 2, 0x9000, 0x6000, b'nvs', 0),
                (b'\xaa\x50', 1, 1, 0xf000, 0x1000, b'phy_init', 0),
                (b'\xaa\x50', 0, 0, 0x10000, 0x300000, b'factory', 0))
    if len(raw) != 0xc00 or not 0 < app_bytes <= 0x300000:
        raise ValueError("Invalid partition table or application bounds")
    for index, definition in enumerate(expected):
        entry = list(struct.unpack('<2sBBLL16sL', raw[index * 32:(index + 1) * 32]))
        entry[5] = entry[5].rstrip(b'\x00')
        if tuple(entry) != definition:
            raise ValueError("Partition table differs from the fixed development layout")
    checksum = b'\xeb\xeb' + b'\xff' * 14 + hashlib.md5(raw[:96]).digest()
    if raw[96:128] != checksum or raw[128:] != b'\xff' * (0xc00 - 128):
        raise ValueError("Partition table checksum or end padding mismatch")


def collect_notices(roots):
    """Preserve available upstream licence texts from explicit dependency roots.

    This is notice collection, not an automated legal verdict or a list of
    components linked into firmware. Never follow symlinks or read ambient roots.
    """
    result = io.BytesIO()
    records = []
    with zipfile.ZipFile(result, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for label, root in sorted(roots.items()):
            if not label or not all(c.isascii() and (c.isalnum() or c == '-') for c in label):
                raise ValueError("Invalid notice source label")
            root = Path(root)
            if root.is_symlink() or not root.is_dir():
                raise ValueError("Missing or symlinked notice source")
            found = 0
            for directory, folders, names in os.walk(root, followlinks=False):
                folders[:] = sorted(name for name in folders if name != '.git' and not (Path(directory) / name).is_symlink())
                for name in sorted(names):
                    path = Path(directory) / name
                    if path.is_symlink() or not path.is_file() or not name.lower().startswith(
                            ('license', 'licence', 'notice', 'copying', 'copyright', 'authors')):
                        continue
                    raw = path.read_bytes()
                    if not raw.strip():
                        continue
                    member = label + '/' + path.relative_to(root).as_posix()
                    archive.writestr(zipfile.ZipInfo(member, (1980, 1, 1, 0, 0, 0)), raw,
                                     compress_type=zipfile.ZIP_DEFLATED)
                    records.append({"path": member, "sha256": inventory.digest(raw), "bytes": len(raw)})
                    found += 1
            if not found:
                raise ValueError("No licence notices found for " + label)
    return result.getvalue(), records


def check_configuration(config, chip="esp32"):
    if chip not in TARGETS or configured_chip(config) != chip:
        raise ValueError("Wrong compiled target")
    lines = config.decode("utf-8").splitlines()
    if any(line not in lines for line in ("CONFIG_MBEDTLS_USE_BUNDLED_PQC=y",
            f'CONFIG_IDF_TARGET="{chip}"', "CONFIG_ESPTOOLPY_FLASHSIZE_4MB=y",
            "CONFIG_MBEDTLS_SSL_PROTO_TLS1_3=y",
            "CONFIG_MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_GROUP_X25519MLKEM768=y",
            "CONFIG_MBEDTLS_SSL_TLS1_3_SIG_MLDSA65=y")) or "CONFIG_MBEDTLS_SSL_PROTO_TLS1_2=y" in lines:
        raise ValueError("Compiled configuration is not the strict PQC client")
    if chip == "esp32s2" and any(line not in lines for line in (
            "CONFIG_ESP_CONSOLE_USB_CDC=y", "CONFIG_ESP_CONSOLE_USB_CDC_RX_BUF_SIZE=1024",
            "CONFIG_CHEERLIGHTSQ_LED_GPIO=33", "CONFIG_CHEERLIGHTSQ_LED_COUNT=1",
            "CONFIG_CHEERLIGHTSQ_LED_BRIGHTNESS=16")):
        raise ValueError("S2 Mini requires native USB and the one-LED low-brightness shield configuration")
    if chip == "esp32s2" and any(line in lines for line in (
            "CONFIG_ESP_CONSOLE_UART_DEFAULT=y", "CONFIG_ESP_CONSOLE_UART_CUSTOM=y",
            "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y", "CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG=y")):
        raise ValueError("S2 Mini setup must use the native USB console only")
    # Pinned IDF bootloader/Kconfig.projbuild defines these as hardware
    # capability/preference metadata, not enabling secure boot or provisioning.
    # Do not allow arbitrary *_SUPPORTED names: unknown security flags fail closed.
    metadata = {"CONFIG_SECURE_BOOT_V1_SUPPORTED=y", "CONFIG_SECURE_BOOT_V2_RSA_SUPPORTED=y",
                "CONFIG_SECURE_BOOT_V2_ECC_SUPPORTED=y", "CONFIG_SECURE_BOOT_V2_PREFERRED=y"}
    forbidden = sorted(line.split("=", 1)[0] for line in lines if line.endswith("=y") and
                       (line == "CONFIG_SPIRAM=y" or line.startswith(
                           ("CONFIG_SECURE_BOOT", "CONFIG_SECURE_FLASH_ENC"))) and line not in metadata)
    if forbidden:
        raise ValueError("Provisioning or external-RAM configuration is not a supported development image: " +
                         ", ".join(forbidden))


def build_file(build, relative):
    if Path(build).is_symlink():
        raise ValueError("Symlink in image output path")
    root = Path(build).resolve(strict=True)
    candidate = root / relative
    # Refuse symlinked parents as well as symlinked leaves.
    if any(path.is_symlink() for path in (candidate, *candidate.parents) if path != root.parent):
        raise ValueError("Symlink in image output path")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError("Image output is outside the exact build")
    raw = resolved.read_bytes()
    if not raw:
        raise ValueError("Empty image output")
    return raw


def assemble(build, config, report, notices, *, now=None, distribution=False):
    """Return a self-contained candidate ZIP and manifest, with no public writes.

    Only the named build outputs/config/notices enter the archive. Every image
    must match the compile report. Candidate status remains explicitly false
    for distribution unless the explicit pinned runtime/notice review passes.
    """
    from ci import cheerlightsq_client as pins
    chip = report.get("target")
    if (report.get("kind") != "compile-only-feasibility" or chip not in TARGETS or
            report.get("flash_bytes") != 4194304 or
            report.get("security_preparation", {}).get("tree") != pins.esp_pqc_security.FIXED_TREE):
        raise ValueError("Unaccepted build or maintained source identity")
    for key, value in (("sdk_commit", pins.IDF), ("esp_pqc_commit", pins.PQC),
                       ("mbedtls_commit", pins.MBEDTLS), ("liboqs_commit", pins.LIBOQS),
                       ("cjson_commit", pins.CJSON), ("container", pins.IMAGE),
                       ("tls13_kconfig_sha256", pins.KCONFIG_TLS13)):
        if report.get(key) != value:
            raise ValueError("Unexpected pinned build input: " + key)
    head = report.get("source_commit", "")
    if len(head) != 40 or any(c not in "0123456789abcdef" for c in head):
        raise ValueError("Invalid exact source revision")
    files = {name: build_file(build, relative) for name, relative in OUTPUTS.items()}
    if not isinstance(config, bytes) or inventory.digest(config) != report.get("sdkconfig_sha256"):
        raise ValueError("Compiled sdkconfig checksum mismatch")
    check_configuration(config, chip)
    files["sdkconfig"] = config
    for name in NOTICES:
        raw = notices.get(name)
        if not isinstance(raw, bytes) or not raw.strip():
            raise ValueError("Missing distribution notice: " + name)
        files[name] = raw
    parts = report.get("parts")
    if not isinstance(parts, list) or len(parts) != 3:
        raise ValueError("Incomplete compile-report layout")
    normalized = []
    for part, name, offset in zip(parts, tuple(OUTPUTS)[:3], (0x1000, 0x8000, 0x10000)):
        if (part.get("file") != OUTPUTS[name] or part.get("offset") != offset or
                part.get("bytes") != len(files[name]) or part.get("sha256") != inventory.digest(files[name])):
            raise ValueError("Compile-report segment mismatch: " + name)
        normalized.append(dict(part, file=name))
    check_partition_table(files["partition-table.bin"], len(files["firmware.bin"]))
    board, _, layout = TARGETS[chip]
    if chip == "esp32s2":
        for name in ("bootloader.bin", "firmware.bin"):
            image = files[name]
            if len(image) < 24 or image[0] != 0xe9 or int.from_bytes(image[12:14], "little") != 2:
                raise ValueError("Not an ESP32-S2 executable image: " + name)
    manifest = {"schema": 1, "board": board, "chip": chip, "profile": "cheerlightsq",
                "source_head": head, "flash_bytes": 4194304, "flash_layout": layout,
                "boot_method": "ESP-IDF unsigned development image", "parts": normalized,
                "sdk_revision": pins.IDF, "sdk_version": "ESP-IDF6.0.3", "build_image": pins.IMAGE,
                "esp_pqc_revision": pins.PQC, "mbedtls_revision": pins.esp_pqc_security.MBED_FIXED,
                "tfpsa_revision": pins.esp_pqc_security.CRYPTO_FIXED,
                "maintenance_tree": pins.esp_pqc_security.FIXED_TREE, "liboqs_revision": pins.LIBOQS,
                "cjson_revision": pins.CJSON, "hardware_tested": False, "pqc_tls": False,
                "tls13_kconfig_sha256": pins.KCONFIG_TLS13,
                "distribution_eligible": bool(distribution), "experimental_candidate": not distribution,
                "sha256": {name: inventory.digest(raw) for name, raw in files.items()}}
    if chip == "esp32s2":
        manifest.update(console="USB CDC ACM", led=dict(S2_LED), psram_enabled=False)
    if distribution:
        manifest["distribution_review"] = distribution_clearance(files)
    files.update(inventory.make_documents(manifest, now))
    manifest["sha256"].update({name: inventory.digest(files[name]) for name in inventory.INVENTORIES})
    inventory.validate_documents(files, manifest)
    files["manifest.json"] = inventory.encoded(manifest)
    files["SHA256SUMS"] = "".join(f"{inventory.digest(raw)}  {name}\n" for name, raw in sorted(files.items())).encode()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for name, raw in sorted(files.items()):
            output.writestr(zipfile.ZipInfo("cheerlightsq/" + name, (1980, 1, 1, 0, 0, 0)),
                            raw, compress_type=zipfile.ZIP_DEFLATED)
    return archive.getvalue(), manifest


def read_archive(raw, target, head):
    """Consume only a complete, explicitly distribution-eligible IDF artifact.

    Existing candidate-only outputs fail closed. No archive member is executed
    or extracted to a filesystem. Upstream run/runner/freshness checks remain
    the publisher's responsibility before this function is called.
    """
    from ci import cheerlightsq_client as pins
    required = set(OUTPUTS) | set(NOTICES) | set(inventory.INVENTORIES) | {"sdkconfig", "manifest.json", "SHA256SUMS"}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        expected = {"cheerlightsq/" + name for name in required}
        if len(archive.namelist()) != len(expected) or set(archive.namelist()) != expected:
            raise ValueError("Unexpected, missing or duplicate ESP-IDF artifact member")
        if any((item.external_attr >> 16) & 0o170000 == 0o120000 for item in archive.infolist()):
            raise ValueError("ESP-IDF artifact symlink refused")
        files = {name: archive.read("cheerlightsq/" + name) for name in required}
    manifest = json.loads(files["manifest.json"])
    if manifest.get("distribution_eligible") is not True:
        raise ValueError("ESP-IDF candidate has not passed distribution clearance")
    chip = target.get("chip", "esp32")
    if (chip not in TARGETS or (target.get("board"), target.get("family"), target.get("flash_layout")) != TARGETS[chip] or
            target.get("offset") != 0x1000 or
            target.get("profile") != "cheerlightsq"):
        raise ValueError("Unsupported ESP-IDF target policy")
    expected = {"source_head": head, "board": target["board"], "chip": chip, "profile": "cheerlightsq",
                "flash_layout": target["flash_layout"], "boot_method": "ESP-IDF unsigned development image",
                "sdk_revision": pins.IDF, "esp_pqc_revision": pins.PQC,
                "mbedtls_revision": pins.esp_pqc_security.MBED_FIXED,
                "tfpsa_revision": pins.esp_pqc_security.CRYPTO_FIXED,
                "maintenance_tree": pins.esp_pqc_security.FIXED_TREE,
                "liboqs_revision": pins.LIBOQS, "cjson_revision": pins.CJSON, "build_image": pins.IMAGE,
                "tls13_kconfig_sha256": pins.KCONFIG_TLS13}
    if any(manifest.get(key) != value for key, value in expected.items()):
        raise ValueError("ESP-IDF artifact identity mismatch")
    hashed = required - set(inventory.INVENTORIES) - {"manifest.json", "SHA256SUMS"}
    if set(manifest.get("sha256", {})) != hashed | set(inventory.INVENTORIES):
        raise ValueError("Incomplete ESP-IDF artifact hash coverage")
    for name, value in manifest["sha256"].items():
        if not files[name] or inventory.digest(files[name]) != value:
            raise ValueError("ESP-IDF artifact checksum mismatch: " + name)
    sums = "".join(f"{inventory.digest(content)}  {name}\n" for name, content in sorted(files.items()) if name != "SHA256SUMS").encode()
    if files["SHA256SUMS"] != sums:
        raise ValueError("ESP-IDF checksum index mismatch")
    check_configuration(files["sdkconfig"], chip)
    if chip == "esp32s2":
        if manifest.get("console") != "USB CDC ACM" or manifest.get("led") != S2_LED or manifest.get("psram_enabled") is not False:
            raise ValueError("Wrong S2 Mini hardware configuration")
        for name in ("bootloader.bin", "firmware.bin"):
            image = files[name]
            if len(image) < 24 or image[0] != 0xe9 or int.from_bytes(image[12:14], "little") != 2:
                raise ValueError("Wrong S2 executable image")
    if manifest.get("distribution_review") != distribution_clearance(files):
        raise ValueError("Missing or mismatched distribution review")
    check_partition_table(files["partition-table.bin"], len(files["firmware.bin"]))
    inventory.validate_documents(files, manifest)
    # The complete original archive is also the immutable downloadable evidence.
    files["build-manifest.json"] = files.pop("manifest.json")
    files["evidence.zip"] = raw
    return files, manifest["flash_bytes"]


def stage_distribution(raw, destination, target, head):
    """Stage an already-cleared archive in the Actions upload directory shape.

    This does not grant clearance, upload files or modify the input archive.
    Upload destination/ as a directory, retaining its cheerlightsq/ child, not
    the candidate ZIP as a file inside another ZIP. Never overwrite a checkout
    or an existing staging directory. Validate everything before any write.
    """
    read_archive(raw, target, head)
    destination = Path(destination).absolute()
    if destination.parent != destination.parent.resolve(strict=True):
        raise ValueError("Symlink in distribution staging path")
    destination.mkdir(mode=0o700, exist_ok=False)
    profile = destination / "cheerlightsq"
    profile.mkdir(mode=0o700)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        # read_archive already checked the complete exact member allowlist,
        # symlinks, hashes, source identity, configuration and flash layout.
        for member in sorted(archive.namelist()):
            name = member.removeprefix("cheerlightsq/")
            with (profile / name).open("xb") as output:
                output.write(archive.read(member))
    return destination
