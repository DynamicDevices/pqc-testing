# Mac tools for the PQC SSH lab — v8

One script builds a separate `ssh`, `ssh-keygen` and `scp`, checks the SSH
algorithms, then stops. It never creates a login key or connects to a server.
It does not replace Apple's SSH, change your PATH or install an SSH server.
OQS-OpenSSH is experimental, not an independently audited production stack.

## 1. Build

Install [Homebrew](https://brew.sh) and Apple's Command Line Tools first
(`xcode-select --install` if needed). Unpack this source-only ZIP, open Terminal
in its folder and run:

```sh
sh mac-client.sh
```

The script installs its Homebrew build dependencies, checks pinned source
downloads, builds only the three client targets with two jobs and installs:

```text
~/.local/oqs-ssh-lab/bin/ssh
~/.local/oqs-ssh-lab/bin/ssh-keygen
~/.local/oqs-ssh-lab/bin/scp
```

That's the complete build. No manual `make` commands or companion compatibility
header are needed. Homebrew manages its dependencies in its existing prefix;
the helper does not invoke sudo. The temporary source directory is printed
for diagnosis. Retain it if the build fails; do not disable compiler checks.

Existing working tools are not overwritten. To build the new set alongside
an older installation, choose a fresh prefix:

```sh
PQC_PREFIX="$HOME/.local/oqs-ssh-lab-v8" sh mac-client.sh
```

Use that prefix instead in all later commands. Your existing login key does
not need replacement. Advanced prepared-toolchain users can set
`PQC_OPENSSL_PREFIX=/path/to/openssl`; the required build tools must be on PATH.

## 2. Create a login key — separately, only if you need one

Existing enrolled users should skip this step. In your own Terminal:

```sh
mkdir -p "$HOME/.ssh"
chmod 700 "$HOME/.ssh"
"$HOME/.local/oqs-ssh-lab/bin/ssh-keygen" -t ssh-mldsa-65 \
  -f "$HOME/.ssh/id_mldsa65_pqc_lab" -C 'your-name-pqc-lab'
```

Choose a strong passphrase. If either key file already exists, stop and inspect
it rather than replacing it. The file without `.pub` is PRIVATE; never send it
or its passphrase to anybody. Give the operator only the `.pub` file, verify
its fingerprint over a separately trusted channel, and wait for enrollment:

```sh
"$HOME/.local/oqs-ssh-lab/bin/ssh-keygen" -lf "$HOME/.ssh/id_mldsa65_pqc_lab.pub"
```

Downloading or building this pack does not grant access. The public web demo
login is not an SSH login. This uses direct public-key authentication, not an
SSH certificate: no CA or Certbot is required. Standard OpenSSH hybrid key
exchange alone does not supply the required ML-DSA host/user authentication.

## 3. Verify the server — separately

This public pack intentionally contains NO host key or `known_hosts` file.
Obtain the server's `ssh_host_mldsa65_key.pub` and a matching `known_hosts_pqc_lab`
entry from your operator through trusted delivery. Verify its fingerprint
independently before installation:

```sh
"$HOME/.local/oqs-ssh-lab/bin/ssh-keygen" -lf ssh_host_mldsa65_key.pub
```

The trust entry must use `[your-hostname]:8893 ssh-mldsa-65 PUBLIC_KEY_DATA`
for the actual hostname/port. Confirm that its public key matches the supplied
host public key; the operator can supply the complete entry. After checking:

```sh
mkdir -p "$HOME/.ssh"
chmod 700 "$HOME/.ssh"
if test -e "$HOME/.ssh/known_hosts_pqc_lab"; then
  echo 'A trust file already exists: inspect it; do not overwrite a pin.'
else
  install -m 600 known_hosts_pqc_lab "$HOME/.ssh/known_hosts_pqc_lab"
fi
```

Never blindly trust `ssh-keyscan`, accept a changed pin or switch off host
checking. Pack checksums detect corruption, not authenticity. The server host
key verifies the server; your `-i` private key proves your identity. Neither
private key is exchanged. The trust file is selected with `UserKnownHostsFile`,
not `-i`. An SSH host key is not an X.509 HTTPS certificate.

## 4. Connect — separately

Replace the example hostname and username with those supplied by your operator.
The DD public lab is `mqtt.dynamicdevices.co.uk`, TCP port `8893`; SSH access
still requires individual enrollment. These example variables live only in
your Terminal; the build does not set them or run these commands.

```sh
PQC_HOST=pqc.example.org
PQC_USER=your-user
"$HOME/.local/oqs-ssh-lab/bin/ssh" -F /dev/null \
  -p 8893 -i "$HOME/.ssh/id_mldsa65_pqc_lab" \
  -o IdentitiesOnly=yes -o IdentityAgent=none \
  -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null \
  -o UserKnownHostsFile="$HOME/.ssh/known_hosts_pqc_lab" \
  -o KexAlgorithms=mlkem768x25519-sha256 \
  -o HostKeyAlgorithms=ssh-mldsa-65 \
  -o PubkeyAcceptedAlgorithms=ssh-mldsa-65 \
  -o Ciphers=aes256-gcm@openssh.com \
  -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no \
  -o ForwardAgent=no -o ForwardX11=no \
  "$PQC_USER@$PQC_HOST"
```

`-F /dev/null` avoids Apple's `UseKeychain` config option, unsupported by this
upstream client. Keep your ordinary SSH configuration unchanged. Host pinning
and algorithm restrictions remain explicit. Root, password and forwarding access
are disabled on the lab. Add `-vvv` for diagnosis: look for the required KEX,
host signature, ML-DSA public-key authentication and successful login. Redact
personal details before sharing logs; never share private keys or passphrases.

## 5. Copy files — separately; server support still needs validation

Modern `scp` uses the server's SFTP subsystem. This pack's added `scp` target
has not yet had native compilation or live transfer acceptance. The lab's SFTP
availability is not yet verified. The command below is the intended usage,
not a recorded successful transfer. It needs no new public port.

After enrollment and trust setup, use the same Terminal variables as above:

```sh
"$HOME/.local/oqs-ssh-lab/bin/scp" \
  -S "$HOME/.local/oqs-ssh-lab/bin/ssh" -F /dev/null \
  -P 8893 -i "$HOME/.ssh/id_mldsa65_pqc_lab" \
  -o IdentitiesOnly=yes -o IdentityAgent=none \
  -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null \
  -o UserKnownHostsFile="$HOME/.ssh/known_hosts_pqc_lab" \
  -o KexAlgorithms=mlkem768x25519-sha256 \
  -o HostKeyAlgorithms=ssh-mldsa-65 \
  -o PubkeyAcceptedAlgorithms=ssh-mldsa-65 \
  -o Ciphers=aes256-gcm@openssh.com \
  -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no \
  -o ForwardAgent=no -o ForwardX11=no \
  ./example.txt "$PQC_USER@$PQC_HOST:./"
```

`-S` explicitly selects the PQC SSH executable, not Apple's stock client.
Uppercase `-P` is scp's port option; ssh uses lowercase `-p`. This uploads an
existing `example.txt` to your own remote home directory. If SFTP is missing,
ask the operator to configure and test it separately; don't silently fall back
to legacy `-O` or relax trust/cryptography. The build performs no transfers.

## Sources and validation

The script checks SHA256 before extraction:

| Source | Pinned commit | Archive SHA256 |
| --- | --- | --- |
| OQS-OpenSSH | `4c308effc8c92dc4bcbfde10327109457626c043` | `750c684c4864eee3545f1fb975c941c5a9056d175b577e2bedf9ec36df16acca` |
| liboqs | `5a1a854b0dc9f2141bdc771c555ee60c37950183` | `83c6e6cff490638312e1e20ed5de593fb5d7bfab162235f6238f519d6a1feafb` |

Dependencies installed by Homebrew are not version-pinned; this is a source-
pinned procedure, not a bit-for-bit reproducible binary build. The experimental
fork needs declaration-only compatibility fixes, embedded in the script.
No crypto implementation, compiler checks or server sandbox are changed here.

Earlier client-only `ssh`/`ssh-keygen` build: Intel macOS 26.7.3, Xcode 26.2,
OpenSSH_10.4-2026-08_p1 / OQS 2026-08 and OpenSSL 3.5.10. The full acceptance
suite was Intel, not Apple Silicon. An ARM64 user build/algorithm query was
also reported successful; it is not an independent full-suite result.

On 4 December 2026, twelve controls against the public lab passed: PQC login;
wrong ML-DSA user rejection; classical KEX rejection; classical host-signature
rejection; classical user-key rejection; wrong host-pin rejection; root rejection;
remote-forwarding rejection; password-only rejection; real interactive terminal
with correct PTY ownership and no user effective/ambient capabilities;
authentication after a 25-second connected delay; and rejection after disposable
key revocation. Test private keys were removed. This is historical connection
evidence, not a fresh run, a security audit or an SSH SBOM/CBOM.

V8's self-contained dependency orchestration and three-tool install passed
mocked-toolchain and shell syntax tests. A fresh Homebrew build, native `scp`
compilation and actual SFTP transfer remain unverified. Existing Docker TLS
inventories do not cover this SSH build or its live deployment.

## What we learned

The first Mac helper unnecessarily built server code incompatible with the
current SDK. Building explicit client targets fixes that without disabling
sandbox or compiler checks. Separate recovery commands were confusing, so the
complete build now stays inside one script.

Remote-command tests missed a real interactive-terminal ownership failure.
The separately approved server correction added CAP_CHOWN to the confined
master's existing SETUID/SETGID/SYS_CHROOT set and raised login grace to 60
seconds. CAP_CHOWN is not limited to PTYs; other confinement/write boundaries
matter. User shells had no effective/ambient capabilities in acceptance tests.
This pack does not deploy those changes. An experimental fork and one tested
access path do not mean every management path is quantum-safe.

MIT for this pack's original code/docs; upstream downloads retain their own
licences. Assisted-by: Briar.
