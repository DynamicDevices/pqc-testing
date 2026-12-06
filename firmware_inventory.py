#!/usr/bin/env python3
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Curated, exact-image inventories; never infer hardware acceptance from a build."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parent
INVENTORIES = ("sbom.spdx.json", "cbom.cdx.json", "provenance.json", "claims.json")
HEX = re.compile(r"[a-f0-9]{64}")
SCHEMA_INDEX = ROOT / "examples/andysc/review/schema-sources.json"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def claims(profile):
    if profile == "cheerlightsq":
        return {"profile": profile, "evidence_status": "built-not-executed-on-hardware",
                "hardware_tested": False, "pqc_tls": False, "secure_boot": False,
                "boot_chain": "ESP ROM loader -> unsigned ESP-IDF bootloader -> factory application",
                "source_test": "firmware/cheerlightsq/esp32/main/client.c",
                "test_scope": "Experimental TLS1.3 X25519MLKEM768 and ML-DSA-65 MQTT colour subscriber",
                "expected_controls": ["valid CA and hostname", "reject wrong hostname", "reject untrusted CA",
                                      "reject classical negotiation", "subscribe cheerlights", "serial colour reception"],
                "observed_controls": [],
                "limits": ["Host interoperability is not physical exact-image acceptance.",
                           "Target peak RAM/stack and colour reception remain to be measured.",
                           "No secure boot, OTA, certification, side-channel or fault-resistance claim.",
                           "RAM-only Wi-Fi setup; public demo broker identity, not private access control."]}
    if profile not in ("baseline", "mldsa44"):
        raise ValueError("Unsupported inventory profile")
    signature = profile == "mldsa44"
    return {
        "profile": profile,
        "evidence_status": "built-not-executed-on-hardware",
        "hardware_tested": False,
        "pqc_tls": False,
        "secure_boot": False,
        "boot_chain": "ESP ROM loader -> unsigned Zephyr ESP Simple Boot; ROM crypto not inventoried",
        "source_test": "src/main.c",
        "test_scope": "ML-DSA-44 public synthetic fixture verification" if signature else "boot/resource baseline only",
        "expected_controls": (["valid signature x5", "reject tampered signature", "reject tampered message",
                               "reject wrong public key", "reject wrong context", "reject truncated signature",
                               "reject oversized signature", "reject empty signature"] if signature else []) + ["RESULT: PASS"],
        "observed_controls": [],
        "limits": ["Expected controls are not observed results; attach separate exact-image serial evidence.",
                   "No Wi-Fi, TLS, MQTT, OTA or firmware-authenticity acceptance is established.",
                   "No private keys, entropy quality, side-channel or fault resistance assessment."],
    }


def build_spec(manifest):
    if manifest["profile"] == "cheerlightsq":
        parts = manifest["parts"]
        expected = (("bootloader.bin", 0x1000, 0x7000), ("partition-table.bin", 0x8000, 0x1000),
                    ("firmware.bin", 0x10000, 0x300000))
        if (manifest.get("flash_bytes") != 4194304 or not isinstance(parts, list) or len(parts) != 3 or
                any(not isinstance(p, dict) or p.get("file") != name or p.get("offset") != offset or
                    type(p.get("bytes")) is not int or not 0 < p["bytes"] <= limit or
                    not HEX.fullmatch(p.get("sha256", "")) or manifest["sha256"].get(name) != p["sha256"]
                    for p, (name, offset, limit) in zip(parts, expected))):
            raise ValueError("Invalid image-bound ESP-IDF layout")
        return ("firmware.bin", "sdkconfig",
                ("sdk_revision", "esp_pqc_revision", "mbedtls_revision", "maintenance_tree", "tls13_kconfig_sha256",
                 "tfpsa_revision", "liboqs_revision", "cjson_revision", "sdk_version", "build_image", "boot_method", "parts") +
                (("distribution_review",) if "distribution_review" in manifest else ()) +
                (("console", "led", "psram_enabled") if manifest["chip"] == "esp32s2" else ()),
                [("Application", "pqc-testing", manifest["source_head"], "https://github.com/DynamicDevices/pqc-testing"),
                 ("SDK", "ESP-IDF", manifest["sdk_revision"], "https://github.com/espressif/esp-idf"),
                 ("EspPQC", "esp-pqc", manifest["esp_pqc_revision"], "https://github.com/espressif/esp-pqc"),
                 ("MbedTLS", "Mbed TLS maintained input", manifest["mbedtls_revision"], "https://github.com/Mbed-TLS/mbedtls"),
                 ("TFPSA", "TF-PSA-Crypto maintained input", manifest["tfpsa_revision"], "https://github.com/Mbed-TLS/TF-PSA-Crypto"),
                 ("LibOQS", "liboqs", manifest["liboqs_revision"], "https://github.com/open-quantum-safe/liboqs"),
                 ("CJSON", "cJSON", manifest["cjson_revision"], "https://github.com/DaveGamble/cJSON")])
    components = [("Application", "pqc-testing", manifest["source_head"], "https://github.com/DynamicDevices/pqc-testing"),
                  ("Zephyr", "Zephyr", manifest["zephyr_revision"], "https://github.com/zephyrproject-rtos/zephyr"),
                  ("Espressif", "hal_espressif", manifest["modules"]["hal_espressif"], "https://github.com/zephyrproject-rtos/hal_espressif"),
                  ("Xtensa", "hal_xtensa", manifest["modules"]["hal_xtensa"], "https://github.com/zephyrproject-rtos/hal_xtensa")]
    if manifest["profile"] == "mldsa44":
        components.append(("Dilithium", "Dilithium reference", manifest["reference_revision"], "https://github.com/pq-crystals/dilithium"))
    return ("zephyr.bin", "zephyr.config",
            ("zephyr_revision", "reference_revision", "modules", "sdk_version", "build_image", "boot_method", "flash_offset"), components)


def make_documents(manifest, now=None):
    """Use build identities, never a scanner's guessed on-device dependencies."""
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    head, profile = manifest["source_head"], manifest["profile"]
    image_file, config_file, build_keys, components = build_spec(manifest)
    if profile == "cheerlightsq" and "distribution_review" in manifest:
        # Version is the verified containing toolchain release, not a guessed
        # upstream libc revision. Exact notices/config/link-map are receipt-bound.
        components += [("RuntimeLIBC", "picolibc (Espressif toolchain runtime)", "esp-15.2.0_20251204",
                        "https://github.com/espressif/crosstool-NG"),
                       ("RuntimeGCC", "GCC runtime libraries with Runtime Library Exception 3.1", "esp-15.2.0_20251204",
                        "https://github.com/espressif/crosstool-NG")]
    image_hash = manifest["sha256"][image_file]
    config_hash = manifest["sha256"][config_file]
    evidence = claims(profile)
    subject = {"board": manifest["board"], "chip": manifest["chip"], "profile": profile,
               "source_head": head, "image_sha256": image_hash, "config_sha256": config_hash}
    if profile == "cheerlightsq":
        subject["layout_sha256"] = digest(encoded(manifest["parts"]))
    name = manifest["board"] + " " + profile
    packages = [{"SPDXID": "SPDXRef-Firmware", "name": name, "versionInfo": head,
                 "downloadLocation": "NOASSERTION", "filesAnalyzed": False,
                 "checksums": [{"algorithm": "SHA256", "checksumValue": image_hash}],
                 "licenseConcluded": "NOASSERTION", "licenseDeclared": "NOASSERTION",
                 "copyrightText": "NOASSERTION"}]
    relations = []
    software = []
    for ref, label, revision, url in components:
        packages.append({"SPDXID": "SPDXRef-" + ref, "name": label, "versionInfo": revision,
                         "downloadLocation": url + "/tree/" + revision, "filesAnalyzed": False,
                         "licenseConcluded": "NOASSERTION", "licenseDeclared": "NOASSERTION",
                         "copyrightText": "NOASSERTION",
                         "comment": "Source input; not proof every source file is linked into firmware."})
        relations.append({"spdxElementId": "SPDXRef-Firmware", "relationshipType": "GENERATED_FROM",
                          "relatedSpdxElement": "SPDXRef-" + ref})
        software.append({"type": "library" if ref != "Application" else "application",
                         "bom-ref": "software:" + ref, "name": label, "version": revision,
                         "externalReferences": [{"type": "vcs", "url": url + "/tree/" + revision}]})
    for ref, label, version in (("Toolchain", "ESP-IDF toolchain", manifest["sdk_version"]),
                                ("BuildImage", "Build container", manifest["build_image"])) if profile == "cheerlightsq" else (
                                ("SDK", "Zephyr SDK", manifest["sdk_version"]),
                                ("BuildImage", "Build container", manifest["build_image"])):
        packages.append({"SPDXID": "SPDXRef-" + ref, "name": label, "versionInfo": version,
                         "downloadLocation": "NOASSERTION", "filesAnalyzed": False,
                         "licenseConcluded": "NOASSERTION", "licenseDeclared": "NOASSERTION",
                         "copyrightText": "NOASSERTION"})
        relations.append({"spdxElementId": "SPDXRef-" + ref, "relationshipType": "BUILD_TOOL_OF",
                          "relatedSpdxElement": "SPDXRef-Firmware"})
    file_records = []
    for filename, value in sorted(manifest["sha256"].items()):
        if filename in INVENTORIES:
            continue  # Inventories cannot contain their own digests.
        ref = "SPDXRef-File-" + digest(filename.encode())[:20]
        file_records.append({"SPDXID": ref, "fileName": "./" + filename,
                             "checksums": [{"algorithm": "SHA256", "checksumValue": value}],
                             "licenseConcluded": "NOASSERTION", "copyrightText": "NOASSERTION"})
        relations.append({"spdxElementId": "SPDXRef-DOCUMENT", "relationshipType": "CONTAINS",
                          "relatedSpdxElement": ref})
    sbom = {"spdxVersion": "SPDX-2.3", "dataLicense": "CC0-1.0", "SPDXID": "SPDXRef-DOCUMENT",
            "name": name + " build inventory", "documentNamespace": "https://dynamicdevices.co.uk/spdx/" + str(uuid.uuid4()),
            "creationInfo": {"created": now, "creators": ["Tool: pqc-firmware-inventory-1"]},
            "documentDescribes": ["SPDXRef-Firmware"], "packages": packages,
            "files": file_records, "relationships": relations,
            "comment": "Curated source/build-input and output inventory, not exhaustive linked-library discovery. "
                       "No licence audit or vulnerability clearance; NOASSERTION is not a licence grant. "
                       "ROM, hardware implementation, full toolchain/container packages and host OS excluded."}
    properties = [{"name": "dd:" + k, "value": str(v)} for k, v in subject.items()]
    properties += [{"name": "dd:evidence-status", "value": evidence["evidence_status"]},
                   {"name": "dd:scope", "value": "Reviewed application crypto only; not exhaustive binary or ROM crypto discovery"},
                   {"name": "dd:boot-chain", "value": evidence["boot_chain"]},
                   {"name": "dd:limits", "value": "Not PQC TLS acceptance, secure boot, vulnerability clearance, certification or hardware acceptance" if profile == "cheerlightsq" else "Not PQC TLS, secure boot, vulnerability clearance, certification or hardware acceptance"}]
    algorithms = []
    dependencies = [{"ref": "firmware", "dependsOn": [s["bom-ref"] for s in software]}]
    if profile == "mldsa44":
        for ref, label, primitive, params in (("mldsa44", "ML-DSA-44", "signature", "44"),
                                               ("shake128", "SHAKE128", "xof", "128"),
                                               ("shake256", "SHAKE256", "xof", "256")):
            algorithms.append({"type": "cryptographic-asset", "bom-ref": "algorithm:" + ref, "name": label,
                               "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": {
                                   "primitive": primitive, "parameterSetIdentifier": params,
                                   "executionEnvironment": "software-plain-ram"}},
                               "properties": [{"name": "dd:evidence-status", "value": "configured source input; not hardware-observed"},
                                              {"name": "dd:source-evidence", "value": "crypto.cmake; src/main.c; pinned Dilithium reference"}]})
        dependencies += [{"ref": "software:Application", "dependsOn": ["algorithm:mldsa44"]},
                         {"ref": "algorithm:mldsa44", "dependsOn": ["software:Dilithium", "algorithm:shake128", "algorithm:shake256"]}]
    if profile == "cheerlightsq":
        for ref, label, primitive, params in (("mlkem768", "ML-KEM-768", "kem", "768"),
                                             ("x25519", "X25519", "key-agree", "25519"),
                                             ("mldsa65", "ML-DSA-65", "signature", "65")):
            algorithms.append({"type": "cryptographic-asset", "bom-ref": "algorithm:" + ref, "name": label,
                               "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": {
                                   "primitive": primitive, "parameterSetIdentifier": params,
                                   "executionEnvironment": "software-plain-ram"}},
                               "properties": [{"name": "dd:evidence-status", "value": "configured; not hardware-observed"}]})
        dependencies += [{"ref": "software:Application", "dependsOn": ["algorithm:" + ref for ref in ("mlkem768", "x25519", "mldsa65")]}]
        dependencies += [{"ref": "algorithm:mlkem768", "dependsOn": ["software:LibOQS"]},
                         {"ref": "algorithm:x25519", "dependsOn": ["software:TFPSA"]},
                         {"ref": "algorithm:mldsa65", "dependsOn": ["software:LibOQS", "software:MbedTLS"]}]
    cbom = {"bomFormat": "CycloneDX", "specVersion": "1.6", "serialNumber": "urn:uuid:" + str(uuid.uuid4()), "version": 1,
            "metadata": {"timestamp": now, "component": {"type": "firmware", "bom-ref": "firmware", "name": name,
                         "version": head, "hashes": [{"alg": "SHA-256", "content": image_hash}]}, "properties": properties},
            "components": software + algorithms, "dependencies": dependencies}
    provenance = {"schema": 1, "subject": subject, "created": now,
                  "build": {key: manifest[key] for key in build_keys},
                  "scope": "Build provenance only; compiler/container identity does not attest physical execution",
                  "schema_sources": json.loads(SCHEMA_INDEX.read_text())}
    return {"sbom.spdx.json": encoded(sbom), "cbom.cdx.json": encoded(cbom),
            "provenance.json": encoded(provenance), "claims.json": encoded(dict(evidence, subject=subject))}


def validate_documents(files, manifest):
    """Check relationships and exact artifact/claim bindings without network or deps."""
    try:
        if manifest.get("hardware_tested", False) or manifest.get("pqc_tls", False):
            raise ValueError("Build manifest overclaims firmware acceptance")
        docs = {name: json.loads(files[name]) for name in INVENTORIES}
        image_file, config_file, build_keys, _ = build_spec(manifest)
        if manifest["profile"] == "cheerlightsq" and any(
                len(files[part["file"]]) != part["bytes"] for part in manifest["parts"]):
            raise ValueError("ESP-IDF segment length mismatch")
        sbom, cbom = docs["sbom.spdx.json"], docs["cbom.cdx.json"]
        subject = docs["provenance.json"]["subject"]
        expected = {"board": manifest["board"], "chip": manifest["chip"], "profile": manifest["profile"],
                    "source_head": manifest["source_head"], "image_sha256": manifest["sha256"][image_file],
                    "config_sha256": manifest["sha256"][config_file]}
        if manifest["profile"] == "cheerlightsq":
            expected["layout_sha256"] = digest(encoded(manifest["parts"]))
        if subject != expected or docs["claims.json"] != dict(claims(manifest["profile"]), subject=expected):
            raise ValueError("Inventory subject/claims mismatch")
        if not HEX.fullmatch(subject["image_sha256"]) or not HEX.fullmatch(subject["config_sha256"]):
            raise ValueError("Invalid image/config digest")
        build = docs["provenance.json"]["build"]
        if any(value != manifest[key] for key, value in build.items()) or set(build) != set(build_keys):
            raise ValueError("Inventory build identity mismatch")
        if sbom["spdxVersion"] != "SPDX-2.3" or cbom["specVersion"] != "1.6" or cbom["bomFormat"] != "CycloneDX":
            raise ValueError("Unsupported inventory format")
        root = next(p for p in sbom["packages"] if p["SPDXID"] == "SPDXRef-Firmware")
        if root["versionInfo"] != subject["source_head"] or root["checksums"] != [{"algorithm": "SHA256", "checksumValue": subject["image_sha256"]}]:
            raise ValueError("SBOM firmware identity mismatch")
        recorded = {p["fileName"][2:]: p["checksums"][0]["checksumValue"] for p in sbom["files"]}
        for name, value in recorded.items():
            if digest(files[name]) != value or manifest["sha256"].get(name) != value:
                raise ValueError("SBOM file mismatch")
        required = ({"firmware.bin", "bootloader.bin", "partition-table.bin", "firmware.elf", "firmware.map", "sdkconfig"}
                    if manifest["profile"] == "cheerlightsq" else {"zephyr.bin", "zephyr.elf", "zephyr.map", "zephyr.config"})
        if not required.issubset(recorded):
            raise ValueError("Missing SBOM outputs")
        properties = {p["name"]: p["value"] for p in cbom["metadata"]["properties"]}
        if any(properties.get("dd:" + key) != str(value) for key, value in expected.items()):
            raise ValueError("CBOM subject mismatch")
        component = cbom["metadata"]["component"]
        if component["version"] != subject["source_head"] or component["hashes"] != [{"alg": "SHA-256", "content": subject["image_sha256"]}]:
            raise ValueError("CBOM firmware identity mismatch")
        refs = [component["bom-ref"]] + [c["bom-ref"] for c in cbom["components"]]
        if len(set(refs)) != len(refs):
            raise ValueError("Duplicate crypto component reference")
        for dep in cbom["dependencies"]:
            if dep["ref"] not in refs or any(ref not in refs for ref in dep["dependsOn"]):
                raise ValueError("Dangling crypto dependency")
        spdx_refs = [sbom["SPDXID"]] + [p["SPDXID"] for p in sbom["packages"] + sbom["files"]]
        if len(set(spdx_refs)) != len(spdx_refs) or any(r["spdxElementId"] not in spdx_refs or r["relatedSpdxElement"] not in spdx_refs for r in sbom["relationships"]):
            raise ValueError("Invalid SPDX relationship")
        expected_names = ({"ML-KEM-768", "X25519", "ML-DSA-65"} if manifest["profile"] == "cheerlightsq" else
                          {"ML-DSA-44", "SHAKE128", "SHAKE256"} if manifest["profile"] == "mldsa44" else set())
        if {c["name"] for c in cbom["components"] if c["type"] == "cryptographic-asset"} != expected_names:
            raise ValueError("Unexpected crypto scope")
        expected_docs = {name: json.loads(raw) for name, raw in make_documents(manifest, sbom["creationInfo"]["created"]).items()}
        for field in ("packages", "files", "relationships", "documentDescribes"):
            if sbom[field] != expected_docs["sbom.spdx.json"][field]:
                raise ValueError("SBOM source/output coverage mismatch")
        for field in ("components", "dependencies", "metadata"):
            if cbom[field] != expected_docs["cbom.cdx.json"][field]:
                raise ValueError("CBOM source/evidence coverage mismatch")
        if docs["provenance.json"]["schema_sources"] != json.loads(SCHEMA_INDEX.read_text()):
            raise ValueError("Inventory schema identity mismatch")
    except (KeyError, TypeError, StopIteration, json.JSONDecodeError) as error:
        raise ValueError("Missing or malformed firmware inventory") from error


def schemas(directory, fetch=False):
    """Reuse the Docker inventory's pinned official schemas; never upload data."""
    result = {}
    for name, spec in json.loads(SCHEMA_INDEX.read_text())["schemas"].items():
        path = directory / name
        if fetch and not path.exists():
            with urllib.request.urlopen(spec["url"], timeout=30) as response:
                raw = response.read()
            value = json.loads(raw)
        else:
            raw = path.read_bytes()
            value = json.loads(raw)
        canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        if digest(canonical) != spec["canonical_sha256"]:
            raise ValueError("Pinned official schema differs: " + name)
        if fetch and not path.exists():
            directory.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        result[name] = value
    return result


def validate_schemas(files, directory):
    import jsonschema
    official = schemas(directory)
    for name, schema in (("sbom.spdx.json", "spdx-schema.json"), ("cbom.cdx.json", "bom-1.6.schema.json")):
        jsonschema.Draft7Validator.check_schema(official[schema])
        jsonschema.Draft7Validator(official[schema]).validate(json.loads(files[name]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema-dir", required=True, type=Path)
    parser.add_argument("--fetch-schemas", action="store_true")
    parser.add_argument("--profile-dir", type=Path)
    args = parser.parse_args()
    schemas(args.schema_dir, fetch=args.fetch_schemas)
    if args.profile_dir:
        directory = args.profile_dir
        manifest = json.loads((directory / "manifest.json").read_text())
        files = {p.name: p.read_bytes() for p in directory.iterdir() if p.is_file()}
        for name in INVENTORIES:
            if digest(files[name]) != manifest["sha256"].get(name):
                raise ValueError("Inventory checksum mismatch: " + name)
        validate_documents(files, manifest)
        validate_schemas(files, args.schema_dir)
        print("PASS official schemas, image/config identities, claims and inventory relationships")


if __name__ == "__main__":
    main()
