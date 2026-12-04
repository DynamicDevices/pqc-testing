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


def make_documents(manifest, now=None):
    """Use build identities, never a scanner's guessed on-device dependencies."""
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    head, profile = manifest["source_head"], manifest["profile"]
    image_hash = manifest["sha256"]["zephyr.bin"]
    config_hash = manifest["sha256"]["zephyr.config"]
    evidence = claims(profile)
    subject = {"board": manifest["board"], "chip": manifest["chip"], "profile": profile,
               "source_head": head, "image_sha256": image_hash, "config_sha256": config_hash}
    name = manifest["board"] + " " + profile
    components = [("Application", "pqc-testing", head, "https://github.com/DynamicDevices/pqc-testing"),
                  ("Zephyr", "Zephyr", manifest["zephyr_revision"], "https://github.com/zephyrproject-rtos/zephyr"),
                  ("Espressif", "hal_espressif", manifest["modules"]["hal_espressif"], "https://github.com/zephyrproject-rtos/hal_espressif"),
                  ("Xtensa", "hal_xtensa", manifest["modules"]["hal_xtensa"], "https://github.com/zephyrproject-rtos/hal_xtensa")]
    if profile == "mldsa44":
        components.append(("Dilithium", "Dilithium reference", manifest["reference_revision"],
                           "https://github.com/pq-crystals/dilithium"))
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
    for ref, label, version in (("SDK", "Zephyr SDK", manifest["sdk_version"]),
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
                   {"name": "dd:limits", "value": "Not PQC TLS, secure boot, vulnerability clearance, certification or hardware acceptance"}]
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
    cbom = {"bomFormat": "CycloneDX", "specVersion": "1.6", "serialNumber": "urn:uuid:" + str(uuid.uuid4()), "version": 1,
            "metadata": {"timestamp": now, "component": {"type": "firmware", "bom-ref": "firmware", "name": name,
                         "version": head, "hashes": [{"alg": "SHA-256", "content": image_hash}]}, "properties": properties},
            "components": software + algorithms, "dependencies": dependencies}
    provenance = {"schema": 1, "subject": subject, "created": now,
                  "build": {key: manifest[key] for key in ("zephyr_revision", "reference_revision", "modules", "sdk_version", "build_image", "boot_method", "flash_offset")},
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
        sbom, cbom = docs["sbom.spdx.json"], docs["cbom.cdx.json"]
        subject = docs["provenance.json"]["subject"]
        expected = {"board": manifest["board"], "chip": manifest["chip"], "profile": manifest["profile"],
                    "source_head": manifest["source_head"], "image_sha256": manifest["sha256"]["zephyr.bin"],
                    "config_sha256": manifest["sha256"]["zephyr.config"]}
        if subject != expected or docs["claims.json"] != dict(claims(manifest["profile"]), subject=expected):
            raise ValueError("Inventory subject/claims mismatch")
        if not HEX.fullmatch(subject["image_sha256"]) or not HEX.fullmatch(subject["config_sha256"]):
            raise ValueError("Invalid image/config digest")
        build = docs["provenance.json"]["build"]
        if any(value != manifest[key] for key, value in build.items()) or set(build) != {
                "zephyr_revision", "reference_revision", "modules", "sdk_version", "build_image", "boot_method", "flash_offset"}:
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
        if not {"zephyr.bin", "zephyr.elf", "zephyr.map", "zephyr.config"}.issubset(recorded):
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
        expected_names = {"ML-DSA-44", "SHAKE128", "SHAKE256"} if manifest["profile"] == "mldsa44" else set()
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
