#!/usr/bin/env python3
"""Build/run Zephyr native_sim application tests with explicitly HOST OpenSSL TLS.

No TAP, root access, firewall changes, hardware access or private source copying.
Assisted-by: Briar
"""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PIN = "41d10b59730406bbab4ca9f1fbbe9e96aafb4966"  # Zephyr v4.5.0
CASES = {"https-pqc-transfer", "mqtt-pqc-round-trip", "mqtt-bad-password",
         "mqtt-forbidden-publish"} | {
    f"{service}-{case}" for service in ("https", "mqtt")
    for case in ("classical-group", "classical-signature", "tls12")}


def results(output, returncode):
    rows = re.findall(r"^SIM_RESULT (PASS|FAIL|ERROR) ([a-z0-9-]+)$", output, re.M)
    if len(rows) != len(CASES) or {name for _, name in rows} != CASES:
        raise RuntimeError("Incomplete/duplicate simulator results; not a pass")
    counts = {s: sum(status == s for status, _ in rows) for s in ("PASS", "FAIL", "ERROR")}
    expected = 2 if counts["ERROR"] else 1 if counts["FAIL"] else 0
    summary = f"SIM_SUMMARY PASS={counts['PASS']} FAIL={counts['FAIL']} ERROR={counts['ERROR']}"
    if returncode != expected or output.splitlines().count(summary) != 1:
        raise RuntimeError("Simulator exit/summary does not match individual tests")
    return {"backend": "Zephyr native_sim application; HOST OpenSSL TLS, NOT embedded TLS",
            "tests": [{"test": name, "status": status} for status, name in rows],
            "counts": counts, "exit": expected}


def hostname(value):
    if len(value) > 253 or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                                    for part in value.split(".")):
        raise argparse.ArgumentTypeError("Use a DNS hostname without scheme, path or port")
    return value


def port(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("Port must be 1..65535")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", type=hostname)
    parser.add_argument("--cafile", type=Path)
    parser.add_argument("--password-file", type=Path)
    parser.add_argument("--username", default="pqc-test")
    parser.add_argument("--https-port", type=port, default=8090)
    parser.add_argument("--mqtt-port", type=port, default=8890)
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--no-build", action="store_true", help="Use the existing local simulator binary")
    options = parser.parse_args(argv)
    if not options.build_only and not all((options.host, options.cafile, options.password_file)):
        parser.error("--host, --cafile and --password-file are required to run tests")
    workspace = os.environ.get("PQC_ZEPHYR_WORKSPACE")
    if not workspace:
        parser.error("Set PQC_ZEPHYR_WORKSPACE to the pinned west workspace parent")
    zephyr = Path(workspace).resolve() / "zephyr"
    build = ROOT / "build-simulator"
    build.mkdir(exist_ok=True)
    try:
        git = shlex.split(os.environ.get("PQC_GIT", "git"))
        revision = subprocess.check_output(git + ["-C", str(zephyr), "rev-parse", "HEAD"], text=True, timeout=15).strip()
        if revision != PIN:
            raise RuntimeError("Unexpected Zephyr revision; use west.yml's pin")
        env = dict(os.environ, ZEPHYR_BASE=str(zephyr), ZEPHYR_TOOLCHAIN_VARIANT="host")
        if not options.no_build:
            with (build / "build.log").open("w") as log:
                subprocess.run(["cmake", "-S", str(ROOT / "simulator"), "-B", str(build), "-G", "Ninja",
                                "-DBOARD=native_sim/native/64", "-DPython3_EXECUTABLE=" + sys.executable],
                               env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
                subprocess.run(["cmake", "--build", str(build), "-j", "4"], env=env,
                               stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
        if options.build_only:
            print(f"BUILD PASS: {build / 'zephyr/zephyr.exe'} (host TLS only)")
            return 0
        env.update(PQC_SIM_HOST=options.host, PQC_SIM_CA=str(options.cafile.resolve()),
                   PQC_SIM_PASSWORD_FILE=str(options.password_file.resolve()), PQC_SIM_USER=options.username,
                   PQC_SIM_HTTPS_PORT=str(options.https_port), PQC_SIM_MQTT_PORT=str(options.mqtt_port))
        process = subprocess.run([str(build / "zephyr/zephyr.exe")], env=env,
                                 capture_output=True, text=True, timeout=150)
        print(process.stdout, end="")
        report = results(process.stdout, process.returncode)
        report.update(zephyr_revision=revision, host=options.host,
                      ports={"https": options.https_port, "mqtt": options.mqtt_port})
        (build / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        print("PASS on a rejection test means an explicit server refusal, not a network failure.")
        print("Not proof of embedded TLS or ESP32 hardware support. Results:", build / "results.json")
        return report["exit"]
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"ERROR: {type(error).__name__}; inspect {build / 'build.log'} for build failures.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
