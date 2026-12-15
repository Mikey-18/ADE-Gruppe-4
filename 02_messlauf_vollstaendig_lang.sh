#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ "$#" -eq 0 ]; then
    echo "========================================================================"
    echo "ACHTUNG: Vollständiger Langzeit-Messlauf (Woche / Monat / Jahr / 6 Jahre)"
    echo "- Lädt echte KV8-Tagesarchive herunter (6 GB bis 2,37 TB)"
    echo "- Dauert je nach Zeitraum viele Minuten bis viele Stunden / mehrere Nächte"
    echo "- Für die schnelle Vorabgabe-Demo stattdessen ./01_messlauf_kurz_demo.sh nutzen!"
    echo "========================================================================"
    echo
fi
if command -v python3 >/dev/null 2>&1; then
    exec python3 -X utf8 -B Skalierung/nacht.py "$@"
elif command -v python >/dev/null 2>&1; then
    exec python -X utf8 -B Skalierung/nacht.py "$@"
else
    echo "Fehler: Python 3 wurde nicht gefunden." >&2
    exit 1
fi
