#!/usr/bin/env python3
"""Build the public source-only SSH pack; never include host or user keys.

Run from the repository root: python3 examples/oqs-ssh/package.py
Assisted-by: Briar. SPDX-License-Identifier: MIT
"""
import hashlib
import io
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
NAME = "dd-pqc-ssh-mac-client-v9-public.zip"


def archive_bytes():
    # Explicit membership prevents accidental credential/log inclusion.
    members = {
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
        "README.md": (ROOT / "examples/oqs-ssh/README.md").read_bytes(),
        "mac-client.sh": (ROOT / "examples/oqs-ssh/mac-client.sh").read_bytes(),
        "pqc-lab.sshconfig": (ROOT / "examples/oqs-ssh/pqc-lab.sshconfig").read_bytes(),
        "use-pqc.sh": (ROOT / "examples/oqs-ssh/use-pqc.sh").read_bytes(),
    }
    members["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n"
        for name, data in sorted(members.items())
    ).encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 4, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100644 << 16)
            archive.writestr(info, data)
    return output.getvalue()


def main():
    destination = ROOT / "site/downloads"
    destination.mkdir(parents=True, exist_ok=True)
    data = archive_bytes()
    (destination / NAME).write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    (destination / (NAME + ".sha256")).write_text(f"{digest}  {NAME}\n")
    print(f"{NAME}: {digest}")


if __name__ == "__main__":
    main()
