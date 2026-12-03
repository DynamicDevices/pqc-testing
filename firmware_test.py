#!/usr/bin/env python3
"""Independent ML-DSA-44 interoperability and raw-firmware verification test.

Generates disposable test keys only. No device or network access.
Assisted-by: Briar
"""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import run

ROOT = run.ROOT
OUT = ROOT / "build-firmware"
CTX = b"zephyr-pqc-test"
ZEPHYR_PIN = "dccb09599635bdff17633fa7e9dab014b91dce90"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def execute(args, expect_success=True):
    result = subprocess.run([str(x) for x in args], capture_output=True,
                            text=True, timeout=30)
    with (OUT / "interop.log").open("a") as log:
        # Arguments identify public test artifacts or ephemeral key paths, not key values.
        log.write("COMMAND " + " ".join(str(x) for x in args) + "\n")
        log.write(result.stdout + result.stderr)
        log.write(f"RETURN {result.returncode}\n")
    if expect_success:
        require(result.returncode == 0, f"Command failed; see {OUT / 'interop.log'}")
    else:
        require(result.returncode == 1, "Expected a verification rejection, not acceptance or a setup error")
    return result


def der(tag, data):
    n = len(data)
    count = (n.bit_length() + 7) // 8
    length = bytes([n]) if n < 128 else bytes([0x80 | count]) + n.to_bytes(count, "big")
    return bytes([tag]) + length + data


def public_der(raw):
    # id-ml-dsa-44: 2.16.840.1.101.3.4.3.17; absent AlgorithmIdentifier parameters.
    require(len(raw) == 1312, "Unexpected ML-DSA-44 public-key length")
    oid = bytes.fromhex("0609608648016503040311")
    return der(0x30, der(0x30, oid) + der(0x03, b"\x00" + raw))


def verify_openssl(image, key, signature, context=CTX, accept=True):
    execute(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin",
             "-inkey", key, "-keyform", "DER", "-in", image,
             "-sigfile", signature, "-pkeyopt", "context-string:" + context.decode()], accept)


def emit_header(path, pk, signature, image):
    changed = bytearray(image)
    changed[len(changed) // 2] ^= 1
    arrays = {"test_pk": pk, "test_sig": signature, "test_message": image,
              "test_tampered_message": changed, "test_context": CTX}
    with path.open("w") as header:
        header.write("/* Generated public test data. Whole raw firmware, not a digest. */\n")
        header.write("#define PQC_FIRMWARE_FIXTURE 1\n")
        for name, value in arrays.items():
            header.write(f"static const unsigned char {name}[{len(value)}] = {{\n")
            for start in range(0, len(value), 16):
                header.write(",".join(f"0x{x:02x}" for x in value[start:start+16]) + ",\n")
            header.write("};\n")


def main():
    OUT.mkdir(exist_ok=True)
    # Avoid mistaking a previous successful result for a failed new invocation.
    report = OUT / "results.json"
    state = {"status": "RUNNING", "scope": "Raw firmware signatures; no bootloader or device access"}
    report.write_text(json.dumps(state, indent=2) + "\n")
    try:
        require(__debug__, "Do not disable verifier checks with Python -O")
        crypto = ROOT / "vendor/dilithium"
        require(execute([run.GIT, "-C", crypto, "rev-parse", "HEAD"]).stdout.strip() == run.PIN,
                "Unexpected reference implementation commit")
        require(not execute([run.GIT, "-C", crypto, "status", "--porcelain"]).stdout.strip(),
                "Reference source checkout is modified")
        zephyr_commit = execute([run.GIT, "-C", run.WORKSPACE / "zephyr", "rev-parse", "HEAD"]).stdout.strip()
        require(zephyr_commit == ZEPHYR_PIN, "Unexpected Zephyr revision for this experiment")
        version = execute(["openssl", "version"]).stdout.strip()
        host_log = ROOT / "host-build.log"
        run.command(["cmake", "-S", str(ROOT / "host"), "-B", str(ROOT / "build-host"),
                     "-G", "Ninja"], host_log)
        run.command(["cmake", "--build", str(ROOT / "build-host")], host_log)
        # A real, freshly checked target firmware build, not a synthetic message.
        baseline, baseline_memory = run.build("nrf-baseline", "nrf52840dk/nrf52840", False)
        image = (baseline / "zephyr/zephyr.bin").read_bytes()
        require(len(image) > 0, "Empty firmware image")
        payload = OUT / "firmware.bin"
        payload.write_bytes(image)
        tool = ROOT / "build-host/firmware_crypto"
        refpk, refsig = OUT / "reference-public.raw", OUT / "reference.sig"
        execute([tool, "sign", payload, refpk, refsig])
        refder = OUT / "reference-public.der"
        refder.write_bytes(public_der(refpk.read_bytes()))
        verify_openssl(payload, refder, refsig)

        # OpenSSL private key lives only inside a private temporary directory.
        ospkder, ossig = OUT / "openssl-public.der", OUT / "openssl.sig"
        with tempfile.TemporaryDirectory(prefix="pqc-test-key-") as temporary:
            private = Path(temporary) / "test-private.pem"
            execute(["openssl", "genpkey", "-algorithm", "ML-DSA-44", "-out", private])
            execute(["openssl", "pkey", "-in", private, "-pubout", "-outform", "DER", "-out", ospkder])
            execute(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", private,
                     "-in", payload, "-out", ossig, "-pkeyopt", "context-string:" + CTX.decode()])
        exported = ospkder.read_bytes()
        rawpk = exported[-1312:]
        require(exported == public_der(rawpk), "Unexpected OpenSSL public-key encoding")
        ospkraw = OUT / "openssl-public.raw"
        ospkraw.write_bytes(rawpk)
        require(len(ossig.read_bytes()) == 2420, "Unexpected signature size")
        execute([tool, "verify", payload, ospkraw, ossig])
        verify_openssl(payload, ospkder, ossig)

        # Independent negative checks: the correct implementation must reject these.
        tampered = bytearray(image)
        tampered[len(tampered) // 2] ^= 1
        tampered_path = OUT / "tampered-firmware.bin"
        tampered_path.write_bytes(tampered)
        verify_openssl(tampered_path, refder, refsig, accept=False)
        execute([tool, "verify", tampered_path, ospkraw, ossig], expect_success=False)
        verify_openssl(payload, refder, refsig, context=b"wrong", accept=False)
        verify_openssl(payload, ospkder, refsig, accept=False)
        truncated = OUT / "truncated.sig"
        truncated.write_bytes(refsig.read_bytes()[:-1])
        verify_openssl(payload, refder, truncated, accept=False)

        fixture_dir = OUT / "openssl-fixture"
        fixture_dir.mkdir(exist_ok=True)
        emit_header(fixture_dir / "fixture.h", rawpk, ossig.read_bytes(), image)
        builds = {}
        for name, board in (("nrf-firmware", "nrf52840dk/nrf52840"),
                            ("qemu-firmware", "qemu_cortex_m3")):
            dest, memory = run.build(name, board, True, fixture_dir=fixture_dir)
            item = {"board": board, "memory_bytes": memory}
            if name.startswith("qemu-"):
                item["emulator"] = run.emulate(dest, name, True, expected_checks=9)
                text = Path(item["emulator"]["log"]).read_text()
                require(f"firmware_payload_bytes={len(image)} " in text, "Wrong embedded image length")
            builds[name] = item
            print(name + ": PASS " + json.dumps(item), flush=True)
        state = {"status": "PASS", "scope": "Raw firmware signatures; not boot or update acceptance",
                 "algorithm": "ML-DSA-44, pure message API with nonempty context",
                 "reference_commit": run.PIN, "zephyr_commit": zephyr_commit,
                 "openssl_version": version, "firmware_bytes": len(image),
                 "firmware_sha256": hashlib.sha256(image).hexdigest(),
                 "openssl_signature_sha256": hashlib.sha256(ossig.read_bytes()).hexdigest(),
                 "independent_checks": {"reference_sign_openssl_verify": "PASS",
                                        "openssl_sign_reference_verify": "PASS",
                                        "negative_cases": 5},
                 "baseline_memory_bytes": baseline_memory, "builds": builds,
                 "limitations": ["No hardware, bootloader or transport tested",
                                 "Public image and tampered copy embedded in flash for test only",
                                 "No production key provisioning or independent specialist review"]}
        report.write_text(json.dumps(state, indent=2) + "\n")
        print("Firmware interoperability: PASS; " + str(report), flush=True)
    except Exception as error:
        state.update(status="FAIL", error=str(error))
        report.write_text(json.dumps(state, indent=2) + "\n")
        raise


if __name__ == "__main__":
    main()
