#!/usr/bin/env bash
# doxcord installer: Termux (Android) and normal Linux.
set -eu

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${DOXCORD_VENV:-$HOME/.doxcord/venv}"

info() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }

IS_TERMUX=0
if [ -n "${TERMUX_VERSION:-}" ] || [ -d /data/data/com.termux/files/usr ]; then
    IS_TERMUX=1
fi

case "$SCRIPT_DIR" in
    */storage/*)
        warn "This project is on shared storage, where Termux cannot run scripts."
        warn "Move it to your home directory first:"
        warn "  mv \"$SCRIPT_DIR\" ~/Doxercord && cd ~/Doxercord && bash install.sh"
        die "Refusing to install from shared storage."
        ;;
esac

if [ "$IS_TERMUX" -eq 1 ]; then
    command -v pkg >/dev/null 2>&1 || die "Termux 'pkg' command not found."
    info "Updating Termux packages"
    pkg update -y
    info "Installing Python and build tools"
    pkg install -y python python-pip python-ensurepip-wheels \
        clang make pkg-config libffi openssl binutils
fi

command -v python3 >/dev/null 2>&1 || die "python3 not found."

if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 13) else 1)'; then
    if [ "$IS_TERMUX" -eq 1 ]; then
        die "Python 3.13+ is required on Termux (curl_cffi has no Android wheel for older versions). Run: pkg upgrade && pkg install python"
    fi
    die "Python 3.13+ is required."
fi

info "Creating virtual environment in $VENV"
ERR_LOG="${TMPDIR:-/tmp}/doxcord-venv.err"
if ! python3 -m venv "$VENV" 2>"$ERR_LOG"; then
    warn "python -m venv failed, falling back to virtualenv"
    cat "$ERR_LOG" >&2 || true
    python3 -m pip install --user --upgrade virtualenv || die "Could not install virtualenv."
    python3 -m virtualenv "$VENV" || die "Could not create virtual environment."
fi

info "Upgrading pip"
"$VENV/bin/python" -m pip install --upgrade pip setuptools wheel

info "Installing discord.py-self and rich (a few minutes on the first run)"
"$VENV/bin/python" -m pip install --upgrade -r "$SCRIPT_DIR/requirements.txt"

if [ "$IS_TERMUX" -eq 1 ]; then
    WRAPPER="$PREFIX/bin/doxcord"
    info "Installing launcher: doxcord"
    cat > "$WRAPPER" <<EOF
#!$PREFIX/bin/bash
exec "$VENV/bin/python" "$SCRIPT_DIR/doxcord.py" "\$@"
EOF
    chmod 755 "$WRAPPER"
fi

chmod +x "$SCRIPT_DIR/run.sh" 2>/dev/null || true

echo
info "Done."
echo "Next:"
if [ "$IS_TERMUX" -eq 1 ]; then
    echo "  doxcord --doctor    # check that everything is installed"
    echo "  doxcord --setup     # save your Discord token"
    echo "  doxcord             # interactive menu"
    echo "  bash run.sh         # same, without the launcher"
    echo
    echo "Tip: run 'termux-setup-storage' once so reports can be saved to"
    echo "     ~/storage/shared/Download/doxcord (visible in your file manager)."
else
    echo "  $VENV/bin/python $SCRIPT_DIR/doxcord.py --setup"
    echo "  $VENV/bin/python $SCRIPT_DIR/doxcord.py"
fi
echo
warn "Use this only on accounts and servers you are allowed to inspect."
