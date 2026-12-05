# Source this from the unpacked pack folder: . ./use-pqc.sh
# Build remains separate. No keys, config files or connections are created.
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
PQC_CLIENT_PREFIX=${PQC_CLIENT_PREFIX:-"$HOME/.local/oqs-ssh-lab"}
PQC_CLIENT_CONFIG=${PQC_CLIENT_CONFIG:-"$PWD/pqc-lab.sshconfig"}
if [ ! -x "$PQC_CLIENT_PREFIX/bin/ssh" ] || [ ! -f "$PQC_CLIENT_CONFIG" ]; then
    printf '%s\n' 'Cannot activate: check the client prefix and run this from the unpacked pack folder.' >&2
    return 1
fi
case "$PQC_CLIENT_PREFIX:$PQC_CLIENT_CONFIG" in
    /*:/*) ;;
    *) printf '%s\n' 'Use absolute PQC_CLIENT_PREFIX and PQC_CLIENT_CONFIG paths.' >&2; return 1 ;;
esac
ssh() {
    "$PQC_CLIENT_PREFIX/bin/ssh" -F "$PQC_CLIENT_CONFIG" "$@"
}
scp() {
    if [ ! -x "$PQC_CLIENT_PREFIX/bin/scp" ]; then
        printf '%s\n' 'scp is not installed in this prefix. Build the three-tool pack in a fresh prefix; your existing ssh/key need not be replaced.' >&2
        return 127
    fi
    "$PQC_CLIENT_PREFIX/bin/scp" -S "$PQC_CLIENT_PREFIX/bin/ssh" -F "$PQC_CLIENT_CONFIG" "$@"
}
printf '%s\n' 'PQC tools active in this Terminal. Use: ssh pqc-lab' \
    'Close this Terminal to return to normal, or run: unset -f ssh scp'
