#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the experimental client on the admitted runner with exact evidence.

Topic runs emit diagnostics only. Main may export a validated image for the
trusted publisher; successful compilation does not prove hardware acceptance.
Assisted-by: Briar
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "espressif/idf@sha256:01ab23e20744721378d1dd9d0fff4fe15e2edd8bd5cdaf02d24597f4ade05a1e"
IDF = "76f5dedd9950a3012fee8fb7d5586df21fc67802"
PQC = "37953195672cbc7502b06fc845fc9219627f31fd"
MBEDTLS = "3deef6a6ef81952c9468419fccd543f9caaebdb6"
LIBOQS = "d9459ff25b8fd6181189ef3ace0e86f206d64dd8"
CJSON = "c859b25da02955fef659d658b8f324b5cde87be3"
TARGET = os.environ.get("CQ_TARGET", "esp32")
if TARGET not in ("esp32", "esp32s2"):
    raise RuntimeError("Unsupported CheerLightsQ target")
ARTIFACT_BOARD = "esp32s2mini" if TARGET == "esp32s2" else "esp32"
JOB = f"cheerlightsq-{TARGET}-feasibility"
KCONFIG_ORIGINAL = "65f97995d2e28ea9917e756956f82f0a2e33840f6a9df930b538cca3815c7c59"
KCONFIG_TLS13 = "affe0301aaf503e706d1dbf9ef0a6b42f23844358c0821a7a0cdf71d180c967b"
TLS13_KCONFIG = Path("/work/mbedtls-tls13.Kconfig")
sys.path.insert(0, str(ROOT))
import ci_runner
sys.path.insert(0, str(ROOT / "ci"))
import esp_pqc_security
import cheerlightsq_artifact


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def git_head(path):
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"],
                                   text=True, timeout=20).strip()


def guard():
    if (os.environ.get("GITHUB_ACTIONS") != "true" or
            os.environ.get("GITHUB_REPOSITORY") != "DynamicDevices/pqc-testing" or
            os.environ.get("RUNNER_NAME") != "dd-esl-proxmox" or
            os.getuid() == 0 or platform.machine() != "x86_64"):
        raise RuntimeError("Firmware builds require the admitted non-root DD runner")


def work_path():
    run_id, attempt = os.environ.get("GITHUB_RUN_ID", ""), os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if not run_id.isdigit() or not attempt.isdigit():
        raise RuntimeError("Missing exact job identity")
    base = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    return base / f"cheerlightsq-{run_id}-{attempt}-{TARGET}"


def docker(work, phase):
    name = work.name + "-" + phase
    seconds = 600 if phase == "prepare" else 1500
    network = "bridge" if phase == "prepare" else "none"
    try:
        run(["docker", "run", "--rm", "--init", "--read-only", "--name", name,
             "--cap-drop=ALL", "--security-opt=no-new-privileges",
             "--user", f"{os.getuid()}:{os.getgid()}", "--network=" + network,
             "--tmpfs", "/tmp:rw,nosuid,nodev", "--mount", f"type=bind,source={work},target=/work",
             "--workdir", "/work", "--env", "HOME=/work/.home",
             "--env", "CCACHE_DIR=/work/.ccache", "--env", "IDF_COMPONENT_MANAGER=0",
             "--env", "PQC_COMPONENT_DIR=/work/esp-pqc",
             "--env", "CJSON_SOURCE_DIR=/work/cjson",
             "--env", "CQ_TARGET=" + TARGET,
             IMAGE, "timeout", "--signal=TERM", "--kill-after=20s", str(seconds) + "s",
             "python3", "/work/pqc-testing/ci/cheerlightsq_client.py", phase], timeout=seconds + 40)
    finally:
        subprocess.run(["docker", "stop", "--time", "15", name], capture_output=True, timeout=30)


def host_build():
    guard()
    ci_runner.main(JOB)
    if not shutil.which("docker"):
        raise RuntimeError("Existing Docker engine required; no host installation")
    work = work_path()
    work.mkdir(mode=0o700)
    (work / ".home").mkdir(mode=0o700)
    # Exact ownership marker is required before disposable build cleanup.
    (work / "owner.json").write_text(json.dumps({"job": JOB, "run": os.environ["GITHUB_RUN_ID"],
                                               "attempt": os.environ["GITHUB_RUN_ATTEMPT"]}))
    source = work / "pqc-testing"
    source.mkdir()
    archive = subprocess.Popen(["git", "archive", "HEAD"], cwd=ROOT, stdout=subprocess.PIPE)
    try:
        run(["tar", "-x", "-C", str(source)], stdin=archive.stdout, timeout=30)
    finally:
        archive.stdout.close()
    if archive.wait(timeout=15):
        raise RuntimeError("Tracked source export failed")
    (work / "source-head.txt").write_text(git_head(ROOT) + "\n")
    if subprocess.run(["docker", "image", "inspect", IMAGE], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=30).returncode:
        run(["docker", "pull", IMAGE], timeout=600)
    docker(work, "prepare")
    # Keep topic outputs diagnostic-only. Main export below validates the full
    # maintained-source, notice/runtime, inventory and image-layout contract.
    output = ROOT / "build-cheerlightsq-report"
    output.mkdir(exist_ok=False)
    try:
        docker(work, "compile")
        # Topic builds retain diagnostics only. Distribution bytes leave the
        # disposable job solely on authenticated main, after full validation.
        stage_main_distribution(work)
    finally:
        # Preserve text-only diagnostics even if later candidate validation
        # fails. The original build exception still fails the job. No images.
        copy_build_reports(work, output)


def stage_main_distribution(work):
    if os.environ.get("GITHUB_REF") != "refs/heads/main":
        return
    policy = json.loads((ROOT / "site/firmware-targets.json").read_text())
    target = next(item for item in policy["targets"] if item["id"] == ARTIFACT_BOARD + "-cheerlightsq")
    cheerlightsq_artifact.stage_distribution(
        (work / "client-distribution.zip").read_bytes(),
        ROOT / "build-cheerlightsq-firmware", target, git_head(ROOT))


def copy_build_reports(work, output):
    for name in ("feasibility.json", "dependency-notices.zip", "build-metadata.zip"):
        source = work / name
        if source.is_symlink():
            raise RuntimeError("Symlinked build report refused")
        if source.is_file():
            with (output / name).open("xb") as destination:
                destination.write(source.read_bytes())


def container_guard():
    if ROOT != Path("/work/pqc-testing") or os.getuid() == 0:
        raise RuntimeError("Container phases require the isolated non-root /work mount")
    if git_head(Path(os.environ["IDF_PATH"])) != IDF:
        raise RuntimeError("SDK revision differs from pinned image source")


def prepare():
    container_guard()
    dep = Path("/work/esp-pqc")
    run(["git", "clone", "--no-checkout", "https://github.com/espressif/esp-pqc.git", str(dep)], timeout=120)
    run(["git", "-C", str(dep), "checkout", "--detach", PQC], timeout=30)
    run(["git", "-C", str(dep), "submodule", "update", "--init", "--recursive"], timeout=360)
    run(["git", "clone", "--no-checkout", "https://github.com/DaveGamble/cJSON.git", "/work/cjson"], timeout=60)
    run(["git", "-C", "/work/cjson", "checkout", "--detach", CJSON], timeout=30)
    verify_dependencies()
    mbed = dep / "components/mbedtls/mbedtls"
    run(["git", "-C", str(mbed), "fetch", "--no-tags", "https://github.com/Mbed-TLS/mbedtls.git",
         esp_pqc_security.MBED_FIXED], timeout=120)
    run(["git", "clone", "--no-checkout", "https://github.com/Mbed-TLS/TF-PSA-Crypto.git",
         "/work/security-crypto"], timeout=120)
    receipt = esp_pqc_security.apply(mbed, Path("/work/security-crypto"))
    Path("/work/security-preparation.json").write_text(json.dumps(receipt, indent=2) + "\n")
    configure_tls13_only(Path(os.environ["IDF_PATH"]), dep, TLS13_KCONFIG)


def tls13_kconfig(source):
    """Honor TLS1.2=n by removing only IDF6.0.3's unconditional select.

    Keep the default and every other SDK option unchanged. Require both exact
    input and output identities; this is not a general Kconfig rewrite.
    """
    if hashlib.sha256(source).hexdigest() != KCONFIG_ORIGINAL:
        raise RuntimeError("Unexpected pinned SDK TLS Kconfig")
    fixed = source.replace(b"        select MBEDTLS_SSL_PROTO_TLS1_2\n", b"")
    if hashlib.sha256(fixed).hexdigest() != KCONFIG_TLS13:
        raise RuntimeError("Unexpected TLS1.3-only Kconfig transformation")
    return fixed


def configure_tls13_only(sdk, dep, output):
    fixed = tls13_kconfig((sdk / "components/mbedtls/Kconfig").read_bytes())
    wrapper = dep / "components/mbedtls/Kconfig"
    original = wrapper.read_bytes()
    include = b'source "$IDF_PATH/components/mbedtls/Kconfig"'
    if original.count(include) != 1:
        raise RuntimeError("Unexpected PQC Kconfig include")
    output.write_bytes(fixed)
    wrapper.write_bytes(original.replace(include, b'source "/work/mbedtls-tls13.Kconfig"'))


def verify_tls13_kconfig(dep):
    original = subprocess.check_output(["git", "-C", str(dep), "show",
                                        PQC + ":components/mbedtls/Kconfig"], timeout=20)
    expected = original.replace(b'source "$IDF_PATH/components/mbedtls/Kconfig"',
                                b'source "/work/mbedtls-tls13.Kconfig"')
    if ((dep / "components/mbedtls/Kconfig").read_bytes() != expected or
            hashlib.sha256(TLS13_KCONFIG.read_bytes()).hexdigest() != KCONFIG_TLS13):
        raise RuntimeError("Modified TLS1.3-only Kconfig adapter")


def verify_dependencies(*, secured=False):
    dep = Path("/work/esp-pqc")
    for path, expected in ((dep, PQC), (dep / "components/mbedtls/mbedtls", MBEDTLS),
                           (dep / "components/liboqs/liboqs", LIBOQS), (Path("/work/cjson"), CJSON)):
        if git_head(path) != expected:
            raise RuntimeError("Unexpected cryptographic dependency revision")
        if secured and expected == MBEDTLS:
            esp_pqc_security.verify(path)
            continue
        status = subprocess.check_output(["git", "-C", str(path), "status", "--porcelain",
                                          "--untracked-files=no", "--ignore-submodules=all"], timeout=20)
        if secured and expected == PQC:
            verify_tls13_kconfig(dep)
            if status != b" M components/mbedtls/Kconfig\n":
                raise RuntimeError("Unexpected PQC source changes outside Kconfig adapter")
        elif status:
            raise RuntimeError("Cryptographic dependency has modified tracked source")


def check_layout(build):
    args = json.loads((build / "flasher_args.json").read_text())
    parts = []
    end = 0
    for start, relative in sorted(args["flash_files"].items(), key=lambda item: int(item[0], 0)):
        start = int(start, 0)
        candidate = build / relative
        path = candidate.resolve(strict=True)
        if not path.is_relative_to(build.resolve()) or candidate.is_symlink():
            raise RuntimeError("Flash file outside exact build")
        size = path.stat().st_size
        if not size or start < end or start + size > 4194304:
            raise RuntimeError("Overlapping, empty or out-of-flash image")
        parts.append({"offset": start, "file": relative, "bytes": size,
                      "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        end = start + size
    if [part["offset"] for part in parts] != [0x1000, 0x8000, 0x10000]:
        raise RuntimeError("Unexpected ESP32 boot/partition/application layout")
    return parts


def check_headers(build):
    commands = json.loads((build / "compile_commands.json").read_text())
    stock = "/opt/esp/idf/components/mbedtls/mbedtls"
    for entry in commands:
        if stock in entry.get("command", "") or stock in entry.get("file", ""):
            raise RuntimeError("Stock and bundled Mbed TLS source/header paths are mixed")
        if "/drivers/pqcp/mldsa-native/" in entry.get("file", ""):
            raise RuntimeError("Unupdated native ML-DSA driver must not enter this liboqs client build")


def compile_client():
    container_guard()
    verify_dependencies(secured=True)
    app = ROOT / "firmware/cheerlightsq/esp32"
    build = Path("/work/client-build")
    # This is a fresh source export/build directory. set-target already runs
    # CMake; appending reconfigure runs that expensive pass a second time.
    # Select the target on the single configure instead. Keep the existing
    # deadline, generated-config guard and stock/bundled-header check.
    run(["idf.py", "-C", str(app), "-B", str(build), "-D", "IDF_TARGET=" + TARGET,
         "reconfigure"], timeout=300)
    check_headers(build)
    # Reject bad generated configuration before spending a complete cross-build.
    cheerlightsq_artifact.check_configuration((app / "sdkconfig").read_bytes(), TARGET)
    run(["idf.py", "-C", str(app), "-B", str(build), "build"], timeout=1100)
    config = (app / "sdkconfig").read_text()
    cheerlightsq_artifact.check_configuration(config.encode(), TARGET)
    required = ("CONFIG_MBEDTLS_SSL_PROTO_TLS1_3=y",
                "CONFIG_MBEDTLS_USE_BUNDLED_PQC=y",
                "CONFIG_MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_GROUP_X25519MLKEM768=y",
                "CONFIG_MBEDTLS_SSL_TLS1_3_SIG_MLDSA65=y")
    if any(line not in config.splitlines() for line in required):
        raise RuntimeError("Built configuration lacks strict PQC support")
    if "CONFIG_MBEDTLS_SSL_PROTO_TLS1_2=y" in config.splitlines():
        raise RuntimeError("Built configuration still enables TLS1.2")
    report = {"kind": "compile-only-feasibility", "target": TARGET, "flash_bytes": 4194304,
              "source_commit": Path("/work/source-head.txt").read_text().strip(),
              "sdk_commit": IDF, "esp_pqc_commit": PQC, "mbedtls_commit": MBEDTLS,
              "liboqs_commit": LIBOQS, "container": IMAGE,
              "cjson_commit": CJSON,
              "sdkconfig_sha256": hashlib.sha256(config.encode()).hexdigest(),
              "tls13_kconfig_sha256": KCONFIG_TLS13,
              "parts": check_layout(build), "distribution_eligible": False,
              "security_preparation": json.loads(Path("/work/security-preparation.json").read_text()),
              "security_gate": "Validate adapted maintenance updates, target and negative controls before distribution",
              "physical_execution": False, "pqc_tls_interop": False,
              "peak_runtime_memory_measured": False, "received_colour": False}
    Path("/work/feasibility.json").write_text(json.dumps(report, indent=2) + "\n")
    export_candidate(build, config.encode(), report)


def build_metadata(build, config):
    """Keep exact linker/config evidence for notice review, without binaries.

    A source-scope licence bundle alone cannot identify the runtime libraries
    actually linked. Collect only the map, generated configuration and exact
    compilation commands; no directory traversal or ambient file collection.
    """
    import io
    import zipfile
    path = build / "cheerlightsq_client.map"
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("Missing or symlinked linker evidence")
    link_map = path.read_bytes()
    archives = sorted(set(re.findall(r"(?:^|[/\\\s])([A-Za-z0-9_.+-]+\.a)(?=[(\s]|$)",
                                     link_map.decode("utf-8"), re.MULTILINE)))
    if not archives:
        raise RuntimeError("Linker evidence contains no archive references")
    commands_path = build / "compile_commands.json"
    if commands_path.is_symlink() or not commands_path.is_file():
        raise RuntimeError("Missing or symlinked compilation evidence")
    commands_raw = commands_path.read_bytes()
    commands = json.loads(commands_raw)
    if not isinstance(commands, list) or not commands:
        raise RuntimeError("Missing compilation commands")
    for entry in commands:
        if (not isinstance(entry, dict) or not isinstance(entry.get("file"), str) or
                not (isinstance(entry.get("command"), str) or isinstance(entry.get("arguments"), list))):
            raise RuntimeError("Malformed compilation evidence")
        command = entry.get("command", "") + " " + " ".join(entry.get("arguments", []))
        if "-fplugin" in command:
            raise RuntimeError("Unreviewed GCC plugin prevents runtime-exception review")
    files = {"sdkconfig": config, "cheerlightsq_client.map": link_map,
             "compile_commands.json": commands_raw}
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), raw,
                             compress_type=zipfile.ZIP_DEFLATED)
    raw = output.getvalue()
    return raw, {"sha256": hashlib.sha256(raw).hexdigest(),
                 "files": {name: hashlib.sha256(value).hexdigest() for name, value in files.items()},
                 "archive_references": archives,
                 "scope": "linker references, not proof every archive member is retained"}


def export_candidate(build, config, report):
    container_guard()
    verify_dependencies(secured=True)
    metadata, metadata_report = build_metadata(build, config)
    Path("/work/build-metadata.zip").write_bytes(metadata)
    report["build_metadata"] = metadata_report
    Path("/work/feasibility.json").write_text(json.dumps(report, indent=2) + "\n")
    sdk = Path(os.environ["IDF_PATH"])
    dep = Path("/work/esp-pqc")
    mbed = dep / "components/mbedtls/mbedtls"
    oqs = dep / "components/liboqs/liboqs"
    compiler = shutil.which("xtensa-esp-elf-gcc") or shutil.which("xtensa-esp32-elf-gcc")
    if not compiler or not Path(compiler).resolve().is_relative_to(Path("/opt/esp/tools")):
        raise RuntimeError("Cannot bind runtime notices to the pinned toolchain")
    roots = {"ESP-IDF": sdk, "ESP-PQC": dep, "MbedTLS": mbed,
             "TFPSA": mbed / "tf-psa-crypto", "liboqs": oqs, "cJSON": Path("/work/cjson"),
             "Toolchain": Path(compiler).resolve().parents[2]}
    bundle, records = cheerlightsq_artifact.collect_notices(roots)
    Path("/work/dependency-notices.zip").write_bytes(bundle)
    notices = {"LICENSE": (ROOT / "LICENSE").read_bytes(),
               "ESP-IDF-LICENSE": (sdk / "LICENSE").read_bytes(),
               "ESP-PQC-LICENSE": (dep / "LICENSE").read_bytes(),
               "MBEDTLS-LICENSE": (mbed / "LICENSE").read_bytes(),
               "TFPSA-LICENSE": (mbed / "tf-psa-crypto/LICENSE").read_bytes(),
               "LIBOQS-LICENSE": (oqs / "LICENSE.txt").read_bytes(),
               "CJSON-LICENSE": Path("/work/cjson/LICENSE").read_bytes(),
               "DEPENDENCY-NOTICES.zip": bundle}
    third_party = ("# CheerLightsQ experimental ESP32 client\n\n"
                   "Source and exact build identities are in manifest.json and the inventories.\n"
                   "Mbed TLS/TF-PSA offer Apache-2.0 OR GPL-2.0-or-later; this build uses the Apache-2.0 option.\n"
                   "Espressif esp-pqc/ESP-IDF use Apache-2.0; cJSON and liboqs use MIT with upstream exceptions.\n"
                   "Selected ML-KEM/ML-DSA reference implementations offer MIT OR Apache-2.0 OR ISC.\n"
                   "DEPENDENCY-NOTICES.zip retains available upstream licence/copyright texts, including SDK and toolchain notices.\n"
                   "It is source-scope notice coverage, not a claim that every bundled source is linked.\n"
                   "The task's hash-pinned SDK Kconfig adapter removes only the unconditional TLS1.2 select so the explicit TLS1.2=n setting is honored.\n"
                   "No commercial wolfSSL is used. Physical TLS/colour/RAM acceptance is pending.\n")
    for relative in ("docs/algorithms/kem/ml_kem.md", "docs/algorithms/sig/ml_dsa.md"):
        third_party += "\n## Pinned upstream implementation metadata\n\n" + (oqs / relative).read_text()
    notices["THIRD_PARTY.md"] = third_party.encode()
    raw, manifest = cheerlightsq_artifact.assemble(build, config, report, notices, distribution=True)
    Path("/work/client-distribution.zip").write_bytes(raw)
    report["distribution_eligible"] = True
    report["security_gate"] = "Experimental web-flash candidate; physical TLS/colour/peak RAM acceptance pending"
    report["candidate"] = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                           "distribution_eligible": True, "notice_records": records,
                           "distribution_review": manifest["distribution_review"],
                           "notice_bundle_sha256": hashlib.sha256(bundle).hexdigest(),
                           "manifest_sha256": hashlib.sha256(cheerlightsq_artifact.inventory.encoded(manifest)).hexdigest()}
    Path("/work/feasibility.json").write_text(json.dumps(report, indent=2) + "\n")


def cleanup():
    guard()
    ci_runner.main(JOB)
    work = work_path()
    if not work.exists():
        return
    if work.is_symlink():
        raise RuntimeError("Refuse symlink cleanup target")
    owner = json.loads((work / "owner.json").read_text())
    if owner != {"job": JOB, "run": os.environ["GITHUB_RUN_ID"], "attempt": os.environ["GITHUB_RUN_ATTEMPT"]}:
        raise RuntimeError("Build ownership mismatch")
    for phase in ("prepare", "compile"):
        subprocess.run(["docker", "stop", "--time", "15", work.name + "-" + phase],
                       capture_output=True, timeout=30)
    shutil.rmtree(work)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("build", "prepare", "compile", "cleanup"))
    phase = parser.parse_args().phase
    {"build": host_build, "prepare": prepare, "compile": compile_client, "cleanup": cleanup}[phase]()
