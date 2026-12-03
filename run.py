#!/usr/bin/env python3
"""Build isolated feasibility images and run bounded ARM-emulator tests.

No device access. QEMU is stopped by the runner after the final result line.
Assisted-by: Briar
"""
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
import time

from elftools.elf.elffile import ELFFile

if not __debug__:
    raise RuntimeError("Do not use python -O: verification assertions must remain enabled")

ROOT = Path(__file__).resolve().parent
WORKSPACE = Path(os.environ.get("PQC_ZEPHYR_WORKSPACE", str(ROOT / "zephyr-workspace")))
SDK = Path(os.environ["ZEPHYR_SDK_INSTALL_DIR"])
GIT = os.environ.get("PQC_GIT", "git")
PIN = "d35ba3fe5449bee3e6d43e1f296c3ca818bd36be"
ENV = dict(os.environ, ZEPHYR_BASE=str(WORKSPACE / "zephyr"),
           ZEPHYR_SDK_INSTALL_DIR=str(SDK),
           PATH=str(ROOT / ".venv/bin") + os.pathsep + os.environ["PATH"])


def command(args, log):
    with log.open("a") as out:
        subprocess.run(args, cwd=WORKSPACE, env=ENV, stdout=out,
                       stderr=subprocess.STDOUT, check=True, timeout=180)


def build(name, board, enabled, fixture_dir=None):
    dest = ROOT / ("build-" + name)
    log = ROOT / (name + "-build.log")
    configure = ["cmake", "-S", str(ROOT), "-B", str(dest), "-G", "Ninja",
             "-DBOARD=" + board, "-DPQC_ENABLED=" + ("ON" if enabled else "OFF"),
             "-DPython3_EXECUTABLE=" + sys.executable,
             "-DFIXTURE_DIR=" + str(fixture_dir or ROOT / "build-host")]
    if board == "qemu_cortex_m3":
        configure.append("-DEXTRA_CONF_FILE=" + str(ROOT / "qemu.conf"))
    command(configure, log)
    command(["cmake", "--build", str(dest), "-j", "8"], log)
    with (dest / "zephyr/zephyr.elf").open("rb") as src:
        elf = ELFFile(src)
        symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        # Both selected boards map flash at zero and SRAM at 0x20000000.
        # Include the flash load image of initialized RAM and linker padding.
        flash_end = max(segment["p_paddr"] + segment["p_filesz"]
                        for segment in elf.iter_segments()
                        if segment["p_type"] == "PT_LOAD" and segment["p_filesz"]
                        and segment["p_paddr"] < 0x20000000)
        measurements = {"flash_used": flash_end, "ram_reserved": symbols["_image_ram_size"]}
        if enabled:
            assert "pqcrystals_dilithium2_ref_verify" in symbols
            assert not any(key in symbols for key in (
                "pqcrystals_dilithium2_ref_keypair", "pqcrystals_dilithium2_ref_signature",
                "randombytes")), "Signing/RNG unexpectedly retained in verifier image"
    return dest, measurements


def emulate(dest, name, enabled, expected_checks=None):
    qemu = SDK / "hosttools/sysroots/x86_64-pokysdk-linux/usr/bin/qemu-system-arm"
    log = ROOT / (name + "-run.log")
    args = [str(qemu), "-machine", "lm3s6965evb", "-cpu", "cortex-m3",
            "-nographic", "-monitor", "none", "-no-reboot",
            "-kernel", str(dest / "zephyr/zephyr.elf")]
    data = b""
    deadline = time.monotonic() + 45
    process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                ready = selector.select(max(0, deadline - time.monotonic()))
                if not ready:
                    break
                part = os.read(process.stdout.fileno(), 4096)
                if not part:
                    break
                data += part
                if b"RESULT: " in data and re.search(rb"RESULT: (PASS|FAIL)\r?\n", data):
                    break
    finally:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
        log.write_bytes(data)
        process.stdout.close()
    text = data.decode(errors="replace")
    assert "RESULT: PASS" in text and "FAIL" not in text, f"Emulator failed: {log}"
    checks = expected_checks if expected_checks is not None else (8 if enabled else 0)
    assert text.count(": PASS") == checks + 1, f"Missing checks: {log}"
    match = re.search(r"main_stack_unused_bytes=(\d+)", text)
    return {"result": "PASS", "checks": checks,
            "main_stack_unused_bytes": int(match[1]) if match else None,
            "log": str(log), "termination": "runner stops QEMU after RESULT"}


def main():
    pin = subprocess.check_output([GIT, "-C", str(ROOT / "vendor/dilithium"),
                                   "rev-parse", "HEAD"], text=True).strip()
    assert pin == PIN, "Unexpected crypto revision"
    assert not subprocess.check_output([GIT, "-C", str(ROOT / "vendor/dilithium"),
                                       "status", "--porcelain"], text=True).strip()
    host = ROOT / "build-host"
    command(["cmake", "-S", str(ROOT / "host"), "-B", str(host), "-G", "Ninja"],
            ROOT / "host-build.log")
    command(["cmake", "--build", str(host)], ROOT / "host-build.log")
    results = {"crypto_commit": pin,
               "zephyr_commit": subprocess.check_output([GIT, "-C", str(WORKSPACE / "zephyr"),
                                                         "rev-parse", "HEAD"], text=True).strip(),
               "scope": "Reference ML-DSA-44 feasibility, not validated or production crypto",
               "builds": {}}
    for name, board, enabled in (("nrf-baseline", "nrf52840dk/nrf52840", False),
                                 ("nrf-pqc", "nrf52840dk/nrf52840", True),
                                 ("qemu-baseline", "qemu_cortex_m3", False),
                                 ("qemu-pqc", "qemu_cortex_m3", True)):
        dest, measurement = build(name, board, enabled)
        item = {"board": board, "memory_bytes": measurement}
        if name.startswith("qemu-"):
            item["emulator"] = emulate(dest, name, enabled)
        results["builds"][name] = item
        print(name + ": PASS " + json.dumps(item), flush=True)
    results["device_testing"] = "Not performed; no hardware was accessed"
    (ROOT / "results.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
