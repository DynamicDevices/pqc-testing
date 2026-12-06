#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Publish verified latest-main firmware with the static site, never compile it.

Artifacts are data: no extracted script is executed. Failed/pending/newer builds
produce unavailable entries, not silent last-good fallback. Assisted-by: Briar.
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import firmware_inventory
import cheerlightsq_artifact

ROOT = Path(__file__).resolve().parent
REPO = "DynamicDevices/pqc-testing"
PACKAGES = {
    "esptool-js": ("https://registry.npmjs.org/esptool-js/-/esptool-js-0.7.1.tgz",
                   "vw1isT5ROHgpRmMG3y6B81dceeZ7O1WhF1x05qFbAlH8N0N/pOQqODzJLA+36lCbOXCw06iA4CWctyrQQ7VeSA=="),
    "noble": ("https://registry.npmjs.org/@noble/hashes/-/hashes-2.4.0.tgz",
              "X5XaVWZIBCT7HHZGm5I7ZQXDwLG+bGXuSrMQAW+7Zvl87h1kmc1ZB1VSRJcpUfoUrGQp4Fkoxm5kZ+Ms+aW+eA=="),
    # esptool's bundle embeds these packages; retain their complete licences too.
    "pako": ("https://registry.npmjs.org/pako/-/pako-2.1.0.tgz",
             "w+eufiZ1WuJYgPXbV/PO3NCMEc3xqylkKHzp8bxp1uW4qaSNQUkwmLLEc3kKsfz8lpV1F8Ht3U1Cm+9Srog2ug=="),
    "atob-lite": ("https://registry.npmjs.org/atob-lite/-/atob-lite-2.0.0.tgz",
                  "LEeSAWeh2Gfa2FtlQE1shxQ8zi5F9GHarrGKz08TMdODD5T4eH6BMsvtnhbWZ+XQn+Gb6om/917ucvRu7l7ukw=="),
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def safe_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or not path.parts:
        raise ValueError("Unsafe archive path")
    return path


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class GitHub:
    def __init__(self, token):
        self.token = token

    def request(self, path):
        request = urllib.request.Request("https://api.github.com/repos/" + REPO + "/" + path,
                                        headers={"Authorization": "Bearer " + self.token,
                                                 "Accept": "application/vnd.github+json"})
        return urllib.request.urlopen(request, timeout=30)

    def json(self, path):
        with self.request(path) as response:
            return json.load(response)

    def archive(self, artifact):
        # Never forward a GitHub token to a redirected object-storage host.
        request = urllib.request.Request(
            f"https://api.github.com/repos/{REPO}/actions/artifacts/{artifact['id']}/zip",
            headers={"Authorization": "Bearer " + self.token})
        try:
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
                data = response.read()
        except urllib.error.HTTPError as error:
            if error.code != 302:
                raise
            url = error.headers["Location"]
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme != "https" or not parsed.hostname or not parsed.hostname.endswith(
                    (".blob.core.windows.net", ".actions.githubusercontent.com", ".githubusercontent.com")):
                raise ValueError("Unexpected artifact storage redirect") from None
            with urllib.request.urlopen(url, timeout=60) as response:
                data = response.read()
        expected = artifact.get("digest", "")
        if expected != "sha256:" + sha256(data):
            raise ValueError("Missing/mismatched GitHub artifact digest")
        return data


def validate_run(run, workflow_id):
    if (run.get("workflow_id") != workflow_id or run.get("head_branch") != "main" or
            run.get("head_repository", {}).get("full_name") != REPO or
            run.get("actor", {}).get("login") != "ajlennon" or
            run.get("event") not in ("push", "workflow_dispatch") or
            not re.fullmatch(r"[a-f0-9]{40}", run.get("head_sha", ""))):
        raise ValueError("Untrusted workflow/source identity")
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        raise ValueError("Latest main build is " + run.get("status", "unknown") + "/" + str(run.get("conclusion")))


def check_fresh(compare, inputs):
    if compare.get("status") not in ("identical", "ahead"):
        raise ValueError("Build source is not an ancestor of current main")
    files = compare.get("files")
    # GitHub compare exposes at most 300 files. A saturated result is incomplete
    # evidence, not permission to assume omitted firmware inputs are unchanged.
    if not isinstance(files, list) or len(files) >= 300:
        raise ValueError("Cannot establish complete source freshness")
    for file in files:
        names = [file.get("filename", ""), file.get("previous_filename", "")]
        if any(name.startswith(prefix) for name in names for prefix in inputs):
            raise ValueError("Newer firmware source exists; await its successful main build")


def latest(api, channel):
    workflow = api.json("actions/workflows/" + channel["workflow"])
    runs = api.json(f"actions/workflows/{workflow['id']}/runs?branch=main&per_page=1")["workflow_runs"]
    if not runs:
        raise ValueError("No main firmware build exists")
    run = runs[0]
    validate_run(run, workflow["id"])
    compare = api.json("compare/" + run["head_sha"] + "...main")
    check_fresh(compare, channel["inputs"])
    jobs = api.json(f"actions/runs/{run['id']}/jobs?filter=latest&per_page=100")["jobs"]
    for name in channel["jobs"]:
        matches = [job for job in jobs if job.get("name") == name]
        if len(matches) != 1 or any(matches[0].get(k) != v for k, v in {
                "status": "completed", "conclusion": "success", "runner_id": 139,
                "runner_name": "dd-esl-proxmox", "runner_group_id": 1}.items()):
            raise ValueError("Missing or untrusted successful runner job: " + name)
    return run


def image_from_archive(data, target, head):
    if target.get("flash_layout") in ("esp-idf-esp32-v1", "esp-idf-esp32s2-v1"):
        return cheerlightsq_artifact.read_archive(data, target, head)
    if target.get("flash_layout") is not None:
        raise ValueError("Unsupported flash layout")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names):
            raise ValueError("Duplicate artifact member")
        for item in archive.infolist():
            safe_path(item.filename)
            if (item.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("Artifact symlinks are forbidden")
        candidates = [name for name in names if name == target["profile"] + "/manifest.json" or
                      name.endswith("/" + target["profile"] + "/manifest.json")]
        if len(candidates) != 1:
            raise ValueError("Missing/ambiguous profile manifest")
        prefix = candidates[0][:-len("manifest.json")]
        manifest = json.loads(archive.read(candidates[0]))
        for key, value in (("source_head", head), ("board", target["board"]),
                           ("profile", target["profile"]), ("chip", target.get("chip", target["artifact_board"]))):
            if manifest.get(key) != value:
                raise ValueError("Artifact identity mismatch: " + key)
        if (manifest.get("boot_method") != "ESP_SIMPLE_BOOT; unsigned development image" or
                int(manifest.get("flash_offset", "-1"), 0) != target["offset"]):
            raise ValueError("Unsupported flash layout")
        config = archive.read(prefix + "zephyr.config").decode()
        flash = re.search(r"^CONFIG_FLASH_SIZE=(\d+)$", config, re.M)
        s2mini = target["artifact_board"] == "esp32s2mini"
        dt_flash = manifest.get("flash_bytes")
        if ((not flash and (type(dt_flash) is not int or dt_flash <= 0)) or
                "CONFIG_ESP_SPIRAM=y" in config or "CONFIG_SPIRAM=y" in config):
            raise ValueError("Unknown flash/PSRAM board configuration")
        # C3 retains Kconfig FLASH_SIZE in KiB; older ESP32 packages used bytes.
        # The builder-validated devicetree size is authoritative when present;
        # accept only these exact unit conversions, never inconsistent capacity.
        if dt_flash is not None and (type(dt_flash) is not int or dt_flash <= 0 or
                                     (flash and int(flash[1]) != dt_flash and int(flash[1]) * 1024 != dt_flash)):
            raise ValueError("Contradictory flash configuration")
        if s2mini:
            # The pinned builder checks chosen flash in compiled devicetree;
            # Zephyr 4.5 S2 no longer emits CONFIG_FLASH_SIZE. Keep its exact
            # image-bound manifest, config and DTS in the evidence bundle.
            required = {"CONFIG_SOC=\"esp32s2\"", "CONFIG_USB_DEVICE_STACK_NEXT=y",
                        "CONFIG_USBD_CDC_ACM_CLASS=y", "CONFIG_CDC_ACM_SERIAL_INITIALIZE_AT_BOOT=y",
                        "CONFIG_STACK_SENTINEL=y",
                        "CONFIG_MAIN_STACK_SIZE=49152"}
            if (type(manifest.get("flash_bytes")) is not int or manifest["flash_bytes"] != 4194304 or
                    manifest.get("psram_enabled") is not False or
                    not required.issubset(config.splitlines()) or
                    (flash and int(flash[1]) != manifest["flash_bytes"] and int(flash[1]) * 1024 != manifest["flash_bytes"])):
                raise ValueError("Unsupported S2 Mini flash/USB/stack configuration")
        # Retain earlier image-bound CONFIG_FLASH_SIZE values in bytes;
        # 4.5 packages carry the builder-validated chosen-devicetree size.
        flash_bytes = dt_flash if dt_flash is not None else int(flash[1])
        image = archive.read(prefix + "zephyr.bin")
        hashes = manifest.get("sha256", {})
        inventory_files = {}
        for leaf, expected in hashes.items():
            if "/" in leaf or "\\" in leaf or leaf in (".", ".."):
                raise ValueError("Unsafe manifest file")
            content = archive.read(prefix + leaf)
            if sha256(content) != expected:
                raise ValueError("Artifact file checksum mismatch: " + leaf)
            inventory_files[leaf] = content
        if any(name not in inventory_files for name in firmware_inventory.INVENTORIES):
            raise ValueError("Missing build-bound SBOM/CBOM evidence; rebuild firmware")
        firmware_inventory.validate_documents(inventory_files, manifest)
        if dt_flash is not None and "zephyr.dts" not in inventory_files:
            raise ValueError("Missing compiled devicetree evidence")
        if sha256(archive.read(prefix + "zephyr.config")) != hashes.get("zephyr.config") or "CONFIG_ESP_SIMPLE_BOOT=y" not in config.splitlines():
            raise ValueError("Unverified/unsupported boot configuration")
        if (sha256(image) != hashes.get("zephyr.bin") or len(image) != manifest.get("image_bytes") or
                target["offset"] + len(image) > flash_bytes):
            raise ValueError("Firmware checksum/size/bounds mismatch")
        files = {"firmware.bin": image, "build-manifest.json": archive.read(candidates[0]),
                 "zephyr.config": archive.read(prefix + "zephyr.config")}
        files.update({name: inventory_files[name] for name in firmware_inventory.INVENTORIES})
        for name in names:
            leaf = name[len(prefix):] if name.startswith(prefix) else ""
            if leaf and "/" not in leaf and ("LICENSE" in leaf or "NOTICE" in leaf or leaf == "THIRD_PARTY.md"):
                content = archive.read(name)
                if sha256(content) != hashes.get(leaf):
                    raise ValueError("Licence notice checksum mismatch")
                files[leaf] = content
        if "LICENSE" not in files or "THIRD_PARTY.md" not in files:
            raise ValueError("Missing distribution notices")
        for dependency in ("ZEPHYR-", "HAL-ESPRESSIF-", "HAL-XTENSA-") + (("DILITHIUM-",) if target["profile"] == "mldsa44" else ()):
            if not any(name.startswith(dependency) and "LICENSE" in name for name in files):
                raise ValueError("Missing upstream licence: " + dependency)
        # A self-contained, image-bound bundle survives the CI artifact's retention.
        bundle = io.BytesIO()
        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as evidence:
            for name, raw in sorted(dict(inventory_files, **{"manifest.json": archive.read(candidates[0])}).items()):
                evidence.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), raw, compress_type=zipfile.ZIP_DEFLATED)
            sums = dict(hashes, **{"manifest.json": sha256(archive.read(candidates[0]))})
            evidence.writestr(zipfile.ZipInfo("SHA256SUMS", (1980, 1, 1, 0, 0, 0)),
                              "".join(f"{value}  {name}\n" for name, value in sorted(sums.items())), compress_type=zipfile.ZIP_DEFLATED)
        files["evidence.zip"] = bundle.getvalue()
        return files, flash_bytes


def vendor(output, cache):
    destination = output / "vendor"
    destination.mkdir()
    for name, (url, integrity) in PACKAGES.items():
        path = cache / (name + "-" + hashlib.sha256(integrity.encode()).hexdigest() + ".tgz")
        if not path.exists():
            with urllib.request.urlopen(url, timeout=30) as response:
                path.write_bytes(response.read())
        raw = path.read_bytes()
        if base64.b64encode(hashlib.sha512(raw).digest()).decode() != integrity:
            raise ValueError("Pinned JavaScript package integrity mismatch: " + name)
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
            for item in archive.getmembers():
                parts = safe_path(item.name).parts
                if not item.isfile() or not parts or parts[0] != "package":
                    continue
                relative = PurePosixPath(*parts[1:])
                if name == "esptool-js":
                    if str(relative) not in ("bundle.js", "LICENSE", "LICENSE.md", "README.md"):
                        continue
                elif name == "noble" and not (str(relative).endswith(".js") or "LICENSE" in str(relative)):
                    continue
                elif name in ("pako", "atob-lite") and not relative.name.upper().startswith(("LICENSE", "NOTICE", "COPYING")):
                    continue
                dest = destination / name / str(relative)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.extractfile(item).read())
    if not (destination / "esptool-js/bundle.js").is_file() or not (destination / "noble/legacy.js").is_file():
        raise ValueError("Pinned browser runtime files missing")
    for package in PACKAGES:
        if not any(path.name.upper().startswith("LICENSE") for path in (destination / package).rglob('*') if path.is_file()):
            raise ValueError("Missing pinned runtime licence: " + package)


def catalogue(api, policy, output):
    result = {"schema": 1, "repository": REPO,
              "generated_at": datetime.now(timezone.utc).isoformat(), "builds": []}
    channels, archives = {}, {}
    for target in policy["targets"]:
        entry = dict(target, available=False)
        try:
            if target.get("blocked"):
                raise ValueError(target["blocked"])
            channel = target["channel"]
            if channel not in channels:
                try:
                    run = latest(api, policy["channels"][channel])
                    artifacts = api.json(f"actions/runs/{run['id']}/artifacts?per_page=100")["artifacts"]
                    channels[channel] = (run, artifacts)
                except Exception as error:
                    channels[channel] = error
            if isinstance(channels[channel], Exception):
                raise channels[channel]
            run, artifacts = channels[channel]
            name = "pqc-" + target["artifact_board"] + "-" + run["head_sha"]
            matches = [a for a in artifacts if a["name"] == name and not a.get("expired")]
            if len(matches) != 1:
                raise ValueError("Missing/expired/ambiguous successful build artifact")
            artifact = matches[0]
            if artifact["id"] not in archives:
                archives[artifact["id"]] = api.archive(artifact)
            files, flash_bytes = image_from_archive(archives[artifact["id"]], target, run["head_sha"])
            # Attempts and content identities prevent a rerun from replacing a URL.
            relative = PurePosixPath("firmware", str(run["id"]), "attempt-" + str(run["run_attempt"]),
                                     target["id"], sha256(files["evidence.zip"]))
            dest = output / str(relative)
            dest.mkdir(parents=True)
            for leaf, content in files.items():
                (dest / leaf).write_bytes(content)
            idf = target.get("flash_layout") in ("esp-idf-esp32-v1", "esp-idf-esp32s2-v1")
            layout = json.loads(files["build-manifest.json"])["parts"] if idf else [
                {"file": "firmware.bin", "offset": target["offset"]}]
            entry.update(available=True, run_id=run["id"], run_attempt=run["run_attempt"], run_url=run["html_url"],
                         source_head=run["head_sha"], workflow_id=run["workflow_id"],
                         flash_bytes=flash_bytes, hardware_tested=False, pqc_tls=False,
                         evidence_sha256=sha256(files["evidence.zip"]),
                         manifest=str(relative / "build-manifest.json"),
                         config=str(relative / ("sdkconfig" if idf else "zephyr.config")),
                         inventories={name: {"path": str(relative / name), "sha256": sha256(files[name])}
                                      for name in firmware_inventory.INVENTORIES + ("evidence.zip",)},
                         parts=[{"path": str(relative / part["file"]), "offset": part["offset"],
                                 "size": len(files[part["file"]]), "sha256": sha256(files[part["file"]])}
                                for part in layout])
        except Exception as error:
            # Do not expose signed storage URLs, tokens or raw infrastructure logs.
            entry["reason"] = str(error) if isinstance(error, ValueError) else "Build metadata unavailable; no stale fallback"
        result["builds"].append(entry)
    (output / "firmware").mkdir(exist_ok=True)
    (output / "firmware/catalog.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build-site")
    parser.add_argument("--offline", action="store_true", help="Preview unavailable builds without GitHub credentials")
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Output already exists; use a fresh isolated output directory")
    if not args.offline:
        import ci_runner
        ci_runner.main("pages")
    shutil.copytree(ROOT / "site", args.output)
    parent = Path(os.environ.get("RUNNER_WORKSPACE", ROOT / "build-cache"))
    cache = parent.parent / ".pqc-web-installer-cache" if "RUNNER_WORKSPACE" in os.environ else parent
    cache.mkdir(mode=0o700, exist_ok=True)
    if cache.is_symlink() or cache.stat().st_uid != os.getuid() or cache.stat().st_mode & 0o022:
        raise SystemExit("Untrusted JavaScript cache directory")
    vendor(args.output, cache)
    class Offline:
        def json(self, path):
            raise ValueError("Offline preview: no firmware build provenance")
    api = Offline() if args.offline else GitHub(os.environ["GH_TOKEN"])
    result = catalogue(api, json.loads((ROOT / "site/firmware-targets.json").read_text()), args.output)
    print(json.dumps({"output": str(args.output), "available": sum(b["available"] for b in result["builds"]),
                      "targets": len(result["builds"])}))


if __name__ == "__main__":
    main()
