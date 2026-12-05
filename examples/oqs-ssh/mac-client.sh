#!/bin/sh
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
# Build a separate user-local client. Never replaces Apple's SSH.
set -eu
[ "$(uname -s)" = Darwin ] || { echo 'This helper is for macOS only.' >&2; exit 1; }
if [ -z "${PQC_OPENSSL_PREFIX:-}" ]; then
    command -v brew >/dev/null || { echo 'Install Homebrew from https://brew.sh first, or supply PQC_OPENSSL_PREFIX with a prepared toolchain.' >&2; exit 1; }
fi
xcode-select -p >/dev/null 2>&1 || { echo 'Run xcode-select --install first.' >&2; exit 1; }
PQC_PREFIX=${PQC_PREFIX:-"$HOME/.local/oqs-ssh-lab"}
[ ! -e "$PQC_PREFIX" ] || { echo "Refusing to overwrite $PQC_PREFIX; choose a fresh PQC_PREFIX." >&2; exit 1; }
if [ -z "${PQC_OPENSSL_PREFIX:-}" ]; then
    brew install autoconf automake cmake ninja openssl@3
fi
for tool in autoconf automake cmake ninja make curl shasum; do
    command -v "$tool" >/dev/null || { echo "Missing $tool; read MAC-CLIENT.md." >&2; exit 1; }
done
PQC_OPENSSL=${PQC_OPENSSL_PREFIX:-}
if [ -z "$PQC_OPENSSL" ]; then
    PQC_OPENSSL=$(brew --prefix openssl@3)
fi
[ -f "$PQC_OPENSSL/include/openssl/ssl.h" ] || { echo 'Run brew install openssl@3.' >&2; exit 1; }
PQC_BUILD=$(mktemp -d "${TMPDIR:-/tmp}/dd-oqs-client.XXXXXX")
case "$PQC_BUILD" in *' '*) echo 'Build path must not contain spaces.' >&2; exit 1;; esac
echo "Building in $PQC_BUILD; keep this directory if diagnosis is needed."
# Declaration-only compatibility fixes for this exact pinned upstream fork.
printf '%s\n' 'struct sshkey;' 'void sshkey_clear_pkey(struct sshkey *);' \
  'struct kex;' 'void kex_reset_keys(struct kex *);' > "$PQC_BUILD/compat.h"
cd "$PQC_BUILD"
curl --fail --location --max-time 120 --output ssh.tar.gz https://codeload.github.com/open-quantum-safe/openssh/tar.gz/4c308effc8c92dc4bcbfde10327109457626c043
curl --fail --location --max-time 120 --output oqs.tar.gz https://codeload.github.com/open-quantum-safe/liboqs/tar.gz/5a1a854b0dc9f2141bdc771c555ee60c37950183
printf '%s  %s\n' 750c684c4864eee3545f1fb975c941c5a9056d175b577e2bedf9ec36df16acca ssh.tar.gz 83c6e6cff490638312e1e20ed5de593fb5d7bfab162235f6238f519d6a1feafb oqs.tar.gz | shasum -a 256 -c -
tar -xzf ssh.tar.gz
tar -xzf oqs.tar.gz
cmake -S liboqs-5a1a854b0dc9f2141bdc771c555ee60c37950183 -B oqs-build -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PQC_BUILD/oqs" \
  -DOPENSSL_ROOT_DIR="$PQC_OPENSSL" -DBUILD_SHARED_LIBS=OFF \
  -DOQS_BUILD_ONLY_LIB=ON -DOQS_DIST_BUILD=ON \
  '-DOQS_MINIMAL_BUILD=KEM_ml_kem_768;SIG_falcon_512;SIG_falcon_1024;SIG_slh_dsa_pure_sha2_128f;SIG_slh_dsa_pure_sha2_256f;SIG_ml_dsa_44;SIG_ml_dsa_65;SIG_ml_dsa_87;SIG_mayo_2;SIG_mayo_3;SIG_mayo_5'
cmake --build oqs-build --parallel 2
cmake --install oqs-build
cd openssh-4c308effc8c92dc4bcbfde10327109457626c043
autoreconf -i
./configure --prefix="$PQC_PREFIX" --sysconfdir="$PQC_PREFIX/etc" \
  --with-ssl-dir="$PQC_OPENSSL" --with-liboqs-dir="$PQC_BUILD/oqs" \
  --with-libs=-lm --with-cflags="-include $PQC_BUILD/compat.h"
# Build client tools only. The server's Darwin sandbox code is incompatible
# with current macOS SDKs; no sandbox or compiler checks are disabled here.
make -j2 ssh ssh-keygen scp
mkdir -p "$PQC_PREFIX/bin"
install -m 755 ssh ssh-keygen scp "$PQC_PREFIX/bin/"
"$PQC_PREFIX/bin/ssh" -V
"$PQC_PREFIX/bin/ssh" -Q key | grep -Fx ssh-mldsa-65
"$PQC_PREFIX/bin/ssh" -Q kex | grep -Fx mlkem768x25519-sha256
printf '\nBuild complete. Client tools:\n  %s/bin/ssh\n  %s/bin/ssh-keygen\n  %s/bin/scp\n' "$PQC_PREFIX" "$PQC_PREFIX" "$PQC_PREFIX"
echo 'No login key was created and no connection was attempted.'
