# Mac tools for the PQC SSH lab — v9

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
PQC_PREFIX="$HOME/.local/oqs-ssh-lab-v9" sh mac-client.sh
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

## 4. Simple commands: configure once, activate in your Terminal

A profile is just a named `Host` entry, not another certificate or account.
Keep your existing client, enrolled key and verified server trust file.
No rebuild is needed just for this configuration change; scp needs a client
installation containing scp.

1. Open `pqc-lab.sshconfig` in the pack. Change `User your-user` to your
   enrolled username (Andy uses `andysc`). For another server, also change the
   hostname/port and obtain its independently verified host trust entry.
2. **Leave this file in the pack. Do not copy it into `~/.ssh/config`.**
   Stock SSH rejects ML-DSA options even in an unrelated Host block.
   If you followed earlier advice and pasted the lab block there, remove only
   that added block, preserving your original settings, keys and trust files.
3. Open Terminal in the unpacked pack folder and activate:

```sh
. ./use-pqc.sh
```

Then use the expected commands with no extra options:

```sh
ssh pqc-lab
scp example.txt pqc-lab:./
scp pqc-lab:./example.txt ./
```

That's the everyday workflow: activate once in each Terminal, then connect/copy
normally. The activation defines two shell functions; it does not edit your
PATH, shell startup files, ordinary SSH config, keys or host-trust files, and
makes no connection. It selects the OQS executables and pack config internally.
Close the Terminal to return to normal, or run `unset -f ssh scp`.

If your client lives elsewhere, set its absolute prefix before activation:

```sh
PQC_CLIENT_PREFIX="$HOME/.local/oqs-ssh-lab-v8"
. ./use-pqc.sh
```

Use the directory you actually installed, not necessarily that example.
Advanced users can set the absolute `PQC_CLIENT_CONFIG` path to activate
from elsewhere. Keep the pack folder in place while using its configuration.

`pqc-lab` is the nickname for the real server, port, user, existing login key,
strict host pin and required PQC algorithms. Only the OQS client reads this
configuration. Its first `IgnoreUnknown UseKeychain` handles Apple's keyword;
the final `Host *` resets scope before including your normal SSH settings for
ordinary hosts. Your Apple configuration stays untouched.

Do not add `-F /dev/null`: it skips the profile. Do not add weaker command-line
overrides. Forwarding and proxy settings are disabled for the lab.

## 5. What scp and ordinary-server connections mean

The scp function selects the OQS SSH executable and the same profile internally.
No `-S` or port flags are needed in everyday use. Modern scp needs the server's
SFTP subsystem, on the same SSH port; no extra public port is needed. Native
compilation of the added scp target and an actual SFTP transfer are still
unverified. If SFTP is missing, ask the operator to configure/test it separately;
don't silently use legacy `-O` or weaken trust.

The OQS client retains conventional SSH compatibility, including conventional
keys and password authentication where the other server permits them. The lab
profile does not require PQC for unrelated hosts. A connection working with
this client alone **does not prove PQC was negotiated**. Our lab requires both
hybrid ML-KEM/X25519 exchange and ML-DSA authentication.

Optional diagnosis after activation: `ssh -G pqc-lab` prints effective settings
without connecting; this is not handshake evidence. `ssh -vvv pqc-lab` should
show the required KEX, ML-DSA host/user signing and successful public-key login.
Never share private keys/passphrases or unredacted personal debug logs.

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

The unchanged v8 build core's dependency orchestration and three-tool install passed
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
