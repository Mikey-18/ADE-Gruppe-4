#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
    exec python3 -X utf8 -B ade.py demo "$@"
elif command -v python >/dev/null 2>&1; then
    exec python -X utf8 -B ade.py demo "$@"
else
    echo "Fehler: Python 3 wurde nicht gefunden." >&2
    exit 1
fi
