# SPDX-License-Identifier: MIT
"""Reproduce upstream 4.1.2 security fixes on Espressif's flattened PQC tree.

No opportunistic branch update, conflict resolution or fallback. Only the exact
review candidate tree is accepted. This does not claim independent auditing.
Assisted-by: Briar
"""
import hashlib
import difflib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

MBED_BASE = "0a8fda272a5a0abef3b47c91bed37185d5a726b1"
MBED_FIXED = "8808d31cdffb1a2c82645a531a96a0f26dd3e8c3"
PQC_BASE = "3deef6a6ef81952c9468419fccd543f9caaebdb6"
CRYPTO_BASE = "a0632be94d883daa0295ac1eabf70359ad94f91b"
CRYPTO_FIXED = "6315e1554bc28fddeb1d8ef7646fc06a5da6aa8e"
FIXED_TREE = "bd7ec42a3f13b4f0b8f6a70307fc45839031f16c"


def git(repo, *args, data=None):
    executable = shutil.which("harness-git") or shutil.which("git")
    return subprocess.run([executable, "-C", str(repo), *args], input=data,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True, timeout=120).stdout


def apply(mbed, crypto):
    if git(mbed, "rev-parse", "HEAD").decode().strip() != PQC_BASE:
        raise RuntimeError("Wrong original PQC dependency")
    if git(mbed, "status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError("Dependency is not pristine before security preparation")
    root_patch = git(mbed, "diff", "--binary", "--full-index", MBED_BASE, MBED_FIXED,
                     "--", ":!framework", ":!tf-psa-crypto", ":!.gitmodules", ":!include/mbedtls/oid.h")
    # Import the old blobs for real three-way application to the flattened tree.
    git(mbed, "fetch", str(crypto.resolve()), CRYPTO_BASE, CRYPTO_FIXED)
    crypto_patch = git(crypto, "diff", "--binary", "--full-index", CRYPTO_BASE,
                       CRYPTO_FIXED, "--", ":!framework", ":!.gitmodules",
                       ":!drivers/pqcp/mldsa-native", ":!drivers/builtin/src/bignum.c")
    # The upstream submodule is a vendored directory in Espressif's tree.
    git(mbed, "apply", "--3way", "--index", data=root_patch)
    git(mbed, "apply", "--3way", "--index", "--directory=tf-psa-crypto", data=crypto_patch)
    bignum_patch = merge_bignum(mbed)
    git(mbed, "apply", "--index", data=bignum_patch)
    # Upstream added C++ linkage exactly where Espressif added the ML-DSA OID.
    # Keep both changes, using the checked-in, source-specific compatibility hunk.
    compatibility = Path(__file__).with_name("esp-pqc-oid-compat.patch").read_bytes()
    git(mbed, "apply", "--index", data=compatibility)
    # Upstream now verifies that both ephemeral inputs were actually supplied.
    # Vendor hybrid branches must mark successful operations, as ECDHE does.
    # Keep the new guard intact; never mark an input before its operation succeeds.
    hybrid_state = Path(__file__).with_name("esp-pqc-hybrid-state.patch").read_bytes()
    git(mbed, "apply", "--index", data=hybrid_state)
    tree = verify(mbed)
    return {"upstream_mbedtls": MBED_FIXED, "upstream_crypto": CRYPTO_FIXED,
            "tree": tree, "root_patch_sha256": hashlib.sha256(root_patch).hexdigest(),
            "crypto_patch_sha256": hashlib.sha256(crypto_patch).hexdigest(),
            "bignum_patch_sha256": hashlib.sha256(bignum_patch).hexdigest(),
            "compatibility_patch_sha256": hashlib.sha256(compatibility).hexdigest(),
            "hybrid_state_patch_sha256": hashlib.sha256(hybrid_state).hexdigest()}


def verify(mbed):
    if git(mbed, "rev-parse", "HEAD").decode().strip() != PQC_BASE:
        raise RuntimeError("Wrong original PQC dependency")
    # Upstream test patch files intentionally contain space-only context lines.
    # Preserve their exact bytes; check all other source for whitespace errors.
    git(mbed, "diff", "--cached", "--check", "--",
        ":!tf-psa-crypto/scripts/data_files/psa-arch-tests/*.patch")
    tree = git(mbed, "write-tree").decode().strip()
    if tree != FIXED_TREE:
        raise RuntimeError("Security preparation produced an unexpected source tree: " + tree)
    if git(mbed, "diff", "--name-only"):
        raise RuntimeError("Unstaged dependency changes after security preparation")
    return tree


def merge_bignum(mbed):
    """Keep Espressif port hooks, taking upstream's corrected prime sieve.

    Bulk mechanical integration of three pinned sources; never resolve arbitrary
    conflicts. Both known conflicts remove an older optional variable-time
    sieve. No RSA generation is used by this ML-DSA-only client.
    """
    target = "tf-psa-crypto/drivers/builtin/src/bignum.c"
    ours = git(mbed, "show", PQC_BASE + ":" + target)
    base = git(mbed, "show", CRYPTO_BASE + ":drivers/builtin/src/bignum.c")
    theirs = git(mbed, "show", CRYPTO_FIXED + ":drivers/builtin/src/bignum.c")
    executable = shutil.which("harness-git") or shutil.which("git")
    with tempfile.TemporaryDirectory(prefix="pqc-security-merge-") as temporary:
        paths = []
        for name, blob in (("vendor", ours), ("base", base), ("upstream", theirs)):
            path = Path(temporary) / name
            path.write_bytes(blob)
            paths.append(str(path))
        merged = subprocess.run([executable, "merge-file", "-p", *paths],
                                capture_output=True, timeout=30)
    pattern = rb"<<<<<<<[^\n]*\n(.*?)=======\n(.*?)>>>>>>>[^\n]*\n"
    conflicts = re.findall(pattern, merged.stdout, re.S)
    if merged.returncode != 2 or len(conflicts) != 2 or any(theirs for _, theirs in conflicts):
        raise RuntimeError("Unexpected bignum merge conflicts")
    if any(b"MBEDTLS_MPI_PRIME_SIEVE_VARIABLE_TIME" not in ours for ours, _ in conflicts):
        raise RuntimeError("Bignum conflict is outside the known prime sieve")
    resolved = re.sub(pattern, lambda match: match.group(2), merged.stdout, flags=re.S)
    if b"<<<<<<<" in resolved or b">>>>>>>" in resolved:
        raise RuntimeError("Unresolved source conflict")
    # The old vendor conditional's opening is in the replaced conflict block;
    # its closing directive is outside it and must be removed as well.
    old_close = b"#endif /* MBEDTLS_MPI_PRIME_SIEVE_VARIABLE_TIME */\n"
    if resolved.count(old_close) != 1:
        raise RuntimeError("Unexpected old prime-sieve conditional")
    resolved = resolved.replace(old_close, b"")
    check_conditionals(resolved)
    patch = "".join(difflib.unified_diff(ours.decode().splitlines(True),
                                       resolved.decode().splitlines(True),
                                       fromfile="a/" + target, tofile="b/" + target)).encode()
    return patch


def check_conditionals(source):
    depth = 0
    for directive in re.findall(rb"^\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b", source, re.M):
        if directive in (b"if", b"ifdef", b"ifndef"):
            depth += 1
        elif directive == b"endif":
            depth -= 1
        elif depth <= 0:
            raise RuntimeError("Unbalanced preprocessor conditional")
        if depth < 0:
            raise RuntimeError("Unbalanced preprocessor conditional")
    if depth:
        raise RuntimeError("Unbalanced preprocessor conditional")
