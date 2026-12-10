#!/usr/bin/env bash
# Run selfaudit with the system Python (no virtualenv or extra packages needed).
set -eu

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/selfaudit.py" "$@"
