#!/usr/bin/env python3
"""Build public ESP32-family test images ONLY on the admitted DD runner.

No flashing, Wi-Fi secrets, broker credentials, host installs or local fallback.
Assisted-by: Briar
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import firmware_inventory
ZEPHYR = "41d10b59730406bbab4ca9f1fbbe9e96aafb4966"  # Zephyr v4.5.0
HAL_ESPRESSIF = "cc81db00233af6020f2fea9fbb0d0098fb3d0d86"
DILITHIUM = "d35ba3fe5449bee3e6d43e1f296c3ca818bd36be"
IMAGE = "ghcr.io/zephyrproject-rtos/ci@sha256:37e841452087905085ffcd82ed44a223f3e7eb86bf9316443a313ae07e09cfe0"
IMAGE_COMPRESSED_BYTES = 6692490107
RUNNER_ID, RUNNER_NAME, RUNNER_GROUP_ID = 139, "dd-esl-proxmox", 1
BOARDS = {
    "esp32": ("esp32_devkitc/esp32/procpu", "esp32", 0x1000),
    "esp32s3": ("esp32s3_devkitc/esp32s3/procpu", "esp32s3", 0),
    "esp32c3": ("esp32c3_devkitm/esp32c3", "esp32c3", 0),
    "esp32s2mini": ("esp32s2_lolin_mini/esp32s2", "esp32s2", 0x1000),
}


def board_build_args(board):
    args = ["-DEXTRA_CONF_FILE=" + str(ROOT / "ci/esp32.conf")]
    if board == "esp32s2mini":
        args = ["-DEXTRA_CONF_FILE=" + str(ROOT / "ci/esp32.conf") + ";" +
                str(ROOT / "ci/s2mini.conf"), "-DSNIPPET=cdc-acm-console",
                "-DDTC_OVERLAY_FILE=" + str(ROOT / "ci/s2mini.overlay")]
    return args


def command(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def github(path, token):
    request = urllib.request.Request("https://api.github.com/" + path, headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def check_assignment(jobs, job_name):
    matches = [j for j in jobs if j["name"] == job_name and j["status"] == "in_progress"]
    if len(matches) != 1:
        raise RuntimeError("Cannot bind this running job to trusted GitHub metadata")
    job = matches[0]
    if (job.get("runner_id"), job.get("runner_name"), job.get("runner_group_id")) != (
            RUNNER_ID, RUNNER_NAME, RUNNER_GROUP_ID):
        raise RuntimeError("Unexpected registered executor; no fallback")


def guard_environment():
    if (os.environ.get("GITHUB_ACTIONS") != "true" or
            os.environ.get("GITHUB_REPOSITORY") != "DynamicDevices/pqc-testing" or
            os.environ.get("RUNNER_NAME") != RUNNER_NAME or platform.machine() != "x86_64"):
        raise RuntimeError("This builder requires the named DD self-hosted CI executor")
    if os.getuid() == 0:
        raise RuntimeError("Runner jobs must use a non-root identity")


def verify_runner(job_name):
    guard_environment()
    token = os.environ.get("GH_TOKEN")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if not token or not run_id.isdigit():
        raise RuntimeError("Missing authenticated Actions job binding")
    jobs = github(f"repos/DynamicDevices/pqc-testing/actions/runs/{run_id}/jobs?filter=latest&per_page=100", token)
    check_assignment(jobs["jobs"], job_name)
    print(json.dumps({"executor_verified": True, "runner_id": RUNNER_ID}))


def preflight(job_name):
    verify_runner(job_name)
    if not all(shutil.which(x) for x in ("docker", "git", "python3")):
        raise RuntimeError("Existing runner lacks Docker/Git/Python; do not install or fall back")
    info = json.loads(subprocess.check_output(["docker", "info", "--format", "{{json .}}"], text=True, timeout=20))
    if info.get("OSType") != "linux" or not info.get("DockerRootDir"):
        raise RuntimeError("Unsupported existing container engine")
    cached = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=20).returncode == 0
    free = shutil.disk_usage(info["DockerRootDir"]).free
    # Conservative expansion allowance based on this exact 6.7GB compressed image,
    # plus west modules/build output. A cached image needs only the latter allowance.
    needed = 8 * 1024**3 + (0 if cached else 3 * IMAGE_COMPRESSED_BYTES)
    if free < needed:
        raise RuntimeError("Insufficient space for the pinned image and build workspace; preserve shared data")
    print(json.dumps({"executor_verified": True, "runner_id": RUNNER_ID,
                      "image_cached": cached, "disk_headroom_ok": True,
                      "hardware_access": False, "host_changes": False}))


def docker(work, arguments, *, network="none", seconds=1800):
    # Only the job workspace is mounted. No Docker socket, host credentials,
    # devices, additional capabilities or privileged execution inside the container.
    name = work.name + ("-prepare" if network == "bridge" else "-compile")
    try:
        return command(["docker", "run", "--rm", "--init", "--read-only", "--name", name,
                    "--cap-drop=ALL", "--security-opt=no-new-privileges",
                    "--user", f"{os.getuid()}:{os.getgid()}",
                    "--network=" + network, "--tmpfs", "/tmp:rw,nosuid,nodev",
                    "--mount", f"type=bind,source={work},target=/work",
                    "--workdir", "/work", "--env", "HOME=/work/.home",
                    "--env", "PYTHONDONTWRITEBYTECODE=1",
                    "--env", "ZEPHYR_SDK_INSTALL_DIR=/opt/toolchains/zephyr-sdk-1.0.1",
                    IMAGE, "timeout", "--signal=TERM", "--kill-after=20s", str(seconds) + "s", *arguments], timeout=seconds+30)
    finally:
        # Exact job-owned names, also covered by the workflow's always-cleanup.
        subprocess.run(["docker", "stop", "--time", "15", name], capture_output=True, timeout=30)


def ensure_image():
    # An existing exact-digest image is already the requested immutable input.
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=20).returncode:
        command(["docker", "pull", IMAGE], timeout=900)


def build(board):
    guard_environment()
    run, attempt = os.environ.get("GITHUB_RUN_ID", ""), os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if not run.isdigit() or not attempt.isdigit():
        raise RuntimeError("Missing job workspace identity")
    base = Path(os.environ["RUNNER_TEMP"]).resolve()
    work = base / f"pqc-esp32-{run}-{attempt}-{board}"
    # Refuse stale/replayed state rather than deleting an unverified directory.
    work.mkdir(mode=0o700)
    (work / ".home").mkdir(mode=0o700)
    (work / "owner.json").write_text(json.dumps({"repository": "DynamicDevices/pqc-testing", "run": run, "attempt": attempt, "board": board}))
    source = work / "pqc-testing"
    source.mkdir()
    # Export tracked source only: no .git credentials, ignored logs or secrets.
    archive = subprocess.Popen(["git", "archive", "HEAD"], cwd=ROOT, stdout=subprocess.PIPE)
    try:
        command(["tar", "-x", "-C", str(source)], stdin=archive.stdout, timeout=30)
    finally:
        archive.stdout.close()
    if archive.wait(timeout=15):
        raise RuntimeError("Source export failed")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=15).strip()
    (work / "source-head.txt").write_text(head + "\n")
    ensure_image()
    docker(work, ["python3", "/work/pqc-testing/ci/esp32_images.py", "prepare-container",
                  "--board", board], network="bridge")
    docker(work, ["/work/.venv/bin/python", "/work/pqc-testing/ci/esp32_images.py", "build-container", "--board", board])
    destination = ROOT / "build-esp32-artifacts" / board
    shutil.copytree(work / "artifacts" / board, destination)
    print(f"Built {board}: baseline and ML-DSA-44 signature verification; hardware execution NOT tested")


def container_guard():
    if Path("/work/pqc-testing/ci/esp32_images.py").resolve() != Path(__file__).resolve() or os.getuid() == 0:
        raise RuntimeError("Container phases require the isolated non-root /work workspace")


def install_build_tools(python):
    # Do not assume the image's CLI tools belong to this Python interpreter.
    # Install only in the disposable workspace, never on the runner host.
    command([python, "-m", "pip", "install", "west==1.5.0", "esptool==5.2.0"], timeout=180)
    command([python, "-m", "west", "--version"], timeout=30)


def update_imported_modules(west):
    # Last matching filter wins. Exclude everything except these pinned projects.
    command(west + ["config", "--", "manifest.project-filter", "-.*,+zephyr,+hal_espressif,+hal_xtensa"], timeout=30)
    # Named project updates cannot resolve imported manifest entries in west1.5.
    command(west + ["update", "--narrow", "--fetch-opt=--depth=1"], timeout=600)


def install_zephyr_requirements(python):
    # The checked-out Zephyr revision, not the image's default interpreter,
    # defines its complete build-time Python requirements (including jsonschema).
    command([python, "-m", "pip", "install", "-r",
             "/work/zephyr/scripts/requirements-base.txt"], timeout=180)
    command([python, "-c", "import jsonschema, elftools, yaml, pykwalify, west"], timeout=30)


def s2mini_patch_specs():
    return ((Path("/work/zephyr"), ZEPHYR, "s2mini-zephyr-cache.patch"),
            (Path("/work/modules/hal/espressif"), HAL_ESPRESSIF, "s2mini-hal-usb.patch"))


def apply_board_patches(board):
    if board != "esp32s2mini":
        return
    for repo, revision, name in s2mini_patch_specs():
        observed = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                           text=True, timeout=15).strip()
        if observed != revision:
            raise RuntimeError("Wrong source revision for S2 USB backport")
        patch = str(ROOT / "ci/patches" / name)
        command(["git", "-C", str(repo), "apply", "--check", patch], timeout=15)
        command(["git", "-C", str(repo), "apply", patch], timeout=15)


def prepare_container(board):
    container_guard()
    command(["python3", "-m", "venv", "--system-site-packages", "/work/.venv"], timeout=60)
    python = "/work/.venv/bin/python"
    install_build_tools(python)
    west = [python, "-m", "west"]
    command(west + ["init", "-l", "pqc-testing"], timeout=60)
    command(west + ["update", "--narrow", "--fetch-opt=--depth=1", "zephyr"], timeout=600)
    update_imported_modules(west)
    if subprocess.check_output(["git", "-C", "zephyr", "rev-parse", "HEAD"], text=True).strip() != ZEPHYR:
        raise RuntimeError("Wrong Zephyr source")
    apply_board_patches(board)
    install_zephyr_requirements(python)
    command([python, str(ROOT / "firmware_inventory.py"), "--schema-dir", "/work/inventory-schemas",
             "--fetch-schemas"], timeout=90)
    ref = Path("/work/pqc-testing/vendor/dilithium")
    ref.parent.mkdir(exist_ok=True)
    command(["git", "init", str(ref)], timeout=15)
    command(["git", "-C", str(ref), "fetch", "--depth=1", "https://github.com/pq-crystals/dilithium.git", DILITHIUM], timeout=180)
    command(["git", "-C", str(ref), "checkout", "--detach", "FETCH_HEAD"], timeout=15)
    if subprocess.check_output(["git", "-C", str(ref), "rev-parse", "HEAD"], text=True).strip() != DILITHIUM:
        raise RuntimeError("Wrong reference source")


def read_config(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if line.startswith("CONFIG_") and "=" in line)


def compiled_flash_bytes(dts):
    # Zephyr 4.5 derives Espressif flash size from chosen DT, not CONFIG_FLASH_SIZE.
    sys.path.insert(0, "/work/zephyr/scripts/dts/python-devicetree/src")
    from devicetree.dtlib import DT
    flash = DT(str(dts)).get_node("/chosen").props["zephyr,flash"].to_path()
    cells = flash.props["reg"].to_nums()
    if len(cells) != 2 or cells[0] != 0:
        raise RuntimeError("Unexpected flash address/size encoding")
    return cells[1]


def check_s2mini_policy(config, flash_bytes):
    observed = dict(flash_bytes=flash_bytes,
                    usb_cdc=config.get("CONFIG_CDC_ACM_SERIAL_INITIALIZE_AT_BOOT") == "y",
                    psram=config.get("CONFIG_ESP_SPIRAM") == "y",
                    stack_sentinel=config.get("CONFIG_STACK_SENTINEL") == "y")
    expected = dict(flash_bytes=4 * 1024 * 1024, usb_cdc=True, psram=False, stack_sentinel=True)
    if observed != expected:
        raise RuntimeError("S2 Mini requires 4MB flash, USB CDC, stack sentinel and PSRAM disabled: " +
                           json.dumps(observed, sort_keys=True))


def package(board, profile, build_dir, output, head):
    zephyr = build_dir / "zephyr"
    config = read_config(zephyr / ".config")
    target, chip, offset = BOARDS[board]
    if config.get("CONFIG_ESP_SIMPLE_BOOT") != "y" or config.get("CONFIG_SOC", "").strip('"') != chip:
        raise RuntimeError("Unexpected boot layout/SoC; do not publish flash instructions")
    flash_bytes = compiled_flash_bytes(zephyr / "zephyr.dts")
    if type(flash_bytes) is not int or flash_bytes <= offset or offset + (zephyr / "zephyr.bin").stat().st_size > flash_bytes:
        raise RuntimeError("Image exceeds compiled flash layout")
    if board == "esp32s2mini":
        check_s2mini_policy(config, flash_bytes)
    destination = output / board / profile
    destination.mkdir(parents=True)
    for name in ("zephyr.bin", "zephyr.elf", "zephyr.map"):
        shutil.copyfile(zephyr / name, destination / name)
    shutil.copyfile(zephyr / ".config", destination / "zephyr.config")
    shutil.copyfile(zephyr / "zephyr.dts", destination / "zephyr.dts")
    shutil.copyfile(ROOT / "LICENSE", destination / "LICENSE")
    shutil.copyfile(ROOT / "THIRD_PARTY.md", destination / "THIRD_PARTY.md")
    if board == "esp32s2mini":
        shutil.copyfile(ROOT / "docs/s2mini-pqc.md", destination / "S2MINI-TEST.md")
        for _, _, name in s2mini_patch_specs():
            shutil.copyfile(ROOT / "ci/patches" / name, destination / name)
        reports = sorted(build_dir.rglob("*.su"))
        if profile == "mldsa44" and not reports:
            raise RuntimeError("Missing compiler stack-usage reports")
        (destination / "stack-usage.txt").write_text("".join(
            f"# {p.relative_to(build_dir)}\n{p.read_text()}\n" for p in reports))
    for label, upstream in (("ZEPHYR", Path("/work/zephyr")),
                            ("HAL-ESPRESSIF", Path("/work/modules/hal/espressif")),
                            ("HAL-XTENSA", Path("/work/modules/hal/xtensa"))):
        for notice in list(upstream.glob("LICENSE*")) + list(upstream.glob("NOTICE*")):
            if notice.is_file():
                shutil.copyfile(notice, destination / (label + "-" + notice.name))
    if profile == "mldsa44":
        ref = ROOT / "vendor/dilithium"
        notices = sorted(ref.glob("LICENSE*"))
        if not notices:
            raise RuntimeError("Missing upstream reference licence")
        for notice in notices:
            shutil.copyfile(notice, destination / ("DILITHIUM-" + notice.name))
        shutil.copyfile(Path("/work/build-host/fixture.h"), destination / "public-fixture.h")
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(destination.iterdir())}
    from elftools.elf.elffile import ELFFile
    with (destination / "zephyr.elf").open("rb") as stream:
        writable = sum(section["sh_size"] for section in ELFFile(stream).iter_sections()
                       if section["sh_flags"] & 3 == 3)
    manifest = {"board": target, "chip": chip, "profile": profile, "source_head": head,
                "zephyr_revision": ZEPHYR, "reference_revision": DILITHIUM if profile == "mldsa44" else None,
                "sdk_version": "1.0.1", "build_image": IMAGE,
                "modules": {name: subprocess.check_output(["git", "-C", "/work/" + path, "rev-parse", "HEAD"], text=True).strip()
                            for name, path in (("hal_espressif", "modules/hal/espressif"), ("hal_xtensa", "modules/hal/xtensa"))},
                "boot_method": "ESP_SIMPLE_BOOT; unsigned development image",
                "flash_offset": hex(offset), "serial_baud": 115200,
                "image_bytes": (destination / "zephyr.bin").stat().st_size, "flash_bytes": flash_bytes,
                "static_writable_section_bytes": writable,
                "main_stack_bytes": int(config["CONFIG_MAIN_STACK_SIZE"], 0),
                "hardware_tested": False, "pqc_tls": False,
                "expectation": "RESULT: PASS; signature acceptance/rejection checks" if profile == "mldsa44" else "RESULT: PASS; baseline boot only",
                "sha256": hashes}
    if board == "esp32s2mini":
        manifest.update(flash_bytes=4 * 1024 * 1024, console="USB CDC ACM; DTR wait up to 30s",
                        psram_enabled=False, advertised_psram_bytes=2 * 1024 * 1024,
                        clone_compatibility="XTVTX S2 Mini V1.0.0: unverified on hardware",
                        source_patches={name: {"base_revision": revision, "sha256": hashes[name]}
                                        for _, revision, name in s2mini_patch_specs()})
    inventories = firmware_inventory.make_documents(manifest)
    for name, content in inventories.items():
        (destination / name).write_bytes(content)
    files = {p.name: p.read_bytes() for p in destination.iterdir() if p.is_file()}
    firmware_inventory.validate_documents(files, manifest)
    firmware_inventory.validate_schemas(inventories, Path("/work/inventory-schemas"))
    hashes.update({name: hashlib.sha256(raw).hexdigest() for name, raw in inventories.items()})
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    hashes["manifest.json"] = hashlib.sha256((destination / "manifest.json").read_bytes()).hexdigest()
    (destination / "SHA256SUMS").write_text("".join(f"{digest}  {name}\n" for name, digest in sorted(hashes.items())))


def cleanup(board):
    guard_environment()
    run, attempt = os.environ.get("GITHUB_RUN_ID", ""), os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if not run.isdigit() or not attempt.isdigit():
        raise RuntimeError("Invalid cleanup scope")
    base = Path(os.environ["RUNNER_TEMP"]).resolve()
    work = base / f"pqc-esp32-{run}-{attempt}-{board}"
    if work.is_symlink() or work.parent != base:
        raise RuntimeError("Unsafe cleanup target")
    if not work.exists():
        return
    owner = {"repository": "DynamicDevices/pqc-testing", "run": run, "attempt": attempt, "board": board}
    if json.loads((work / "owner.json").read_text()) != owner:
        raise RuntimeError("Unrecognised workspace owner; preserve it")
    for phase in ("prepare", "compile"):
        subprocess.run(["docker", "stop", "--time", "15", work.name + "-" + phase], capture_output=True, timeout=30)
    shutil.rmtree(work)
    print("Removed only this job's disposable container workspace; shared runner/image cache preserved")


def build_container(board):
    container_guard()
    head = Path("/work/source-head.txt").read_text().strip()
    sdk = Path(os.environ["ZEPHYR_SDK_INSTALL_DIR"])
    if (sdk / "sdk_version").read_text().strip() != "1.0.1":
        raise RuntimeError("Wrong SDK")
    env = dict(os.environ, ZEPHYR_BASE="/work/zephyr", PATH="/work/.venv/bin:" + os.environ["PATH"])
    command(["cmake", "-S", str(ROOT / "host"), "-B", "/work/build-host", "-G", "Ninja"], env=env, timeout=60)
    command(["cmake", "--build", "/work/build-host", "--target", "fixture", "-j", "2"], env=env, timeout=180)
    # Profiles share board/Kconfig/toolchain. Snapshot baseline first, then
    # reconfigure application sources only; Ninja retains unchanged Zephyr objects.
    # Each board/job still gets its own fresh disposable workspace.
    directory = Path("/work") / f"build-{board}"
    for profile in ("baseline", "mldsa44"):
        command(["cmake", "-S", str(ROOT), "-B", str(directory), "-G", "Ninja",
                 "-DBOARD=" + BOARDS[board][0], "-DPQC_ENABLED=" + ("ON" if profile == "mldsa44" else "OFF"),
                 "-DFIXTURE_DIR=/work/build-host", "-DPython3_EXECUTABLE=" + sys.executable,
                 *board_build_args(board)], env=env, timeout=180)
        command(["cmake", "--build", str(directory), "-j", "2"], env=env, timeout=600)
        package(board, profile, directory, Path("/work/artifacts"), head)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("verify-runner", "preflight", "build", "cleanup", "prepare-container", "build-container"))
    parser.add_argument("--board", choices=BOARDS)
    parser.add_argument("--job-name")
    args = parser.parse_args(argv)
    try:
        if args.phase == "preflight": preflight(args.job_name)
        elif args.phase == "verify-runner": verify_runner(args.job_name)
        elif args.phase == "prepare-container" and args.board: prepare_container(args.board)
        elif args.phase == "build" and args.board: build(args.board)
        elif args.phase == "cleanup" and args.board: cleanup(args.board)
        elif args.phase == "build-container" and args.board: build_container(args.board)
        else: parser.error("--board required")
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
