#!/usr/bin/env bash
# Run doxcord from the virtual environment created by install.sh.
set -eu

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${DOXCORD_VENV:-$HOME/.doxcord/venv}"

if [ ! -x "$VENV/bin/python" ]; then
    echo "doxcord is not installed yet. Run: bash \"$SCRIPT_DIR/install.sh\"" >&2
    exit 1
fi

if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock
    trap 'termux-wake-unlock' EXIT INT TERM
fi

status=0
"$VENV/bin/python" "$SCRIPT_DIR/doxcord.py" "$@" || status=$?
exit "$status"
