#!/usr/bin/env bash
#
# start.sh — „gemeinsam finanziert" lokal starten.
#
# Beim ersten Aufruf wird die virtuelle Umgebung eingerichtet; danach läuft die
# App auf Port 8000 (anderer Port als Argument). Die erste Einrichtung passiert
# im Browser: http://127.0.0.1:8000/ führt in den Einrichtungs-Wizard.
#
# Verwendung:
#   ./start.sh          # Start auf http://127.0.0.1:8000
#   ./start.sh 8080     # anderer Port
#
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"

PORT="${1:-8000}"
VENV=".venv"

if [ ! -x "$VENV/bin/python" ]; then
  echo "Erstinstallation: lege virtuelle Umgebung an und installiere Abhängigkeiten ..."
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install --upgrade pip >/dev/null
  "$VENV/bin/pip" install -e .
  echo "Fertig eingerichtet."
fi

if (exec 3<>"/dev/tcp/127.0.0.1/${PORT}") 2>/dev/null; then
  exec 3>&- 3<&-
  echo "Port ${PORT} ist bereits belegt — läuft dort schon etwas?" >&2
  echo "Starte mit einem anderen Port, z. B.:  ./start.sh 8080" >&2
  exit 1
fi

echo "Starte gemeinsam finanziert auf http://127.0.0.1:${PORT}  —  Strg+C beendet."
# --no-access-log: Zugangs-Links stehen im URL-Pfad und gehören in kein Log
# (gleiche Härtung wie im Dockerfile; siehe docs/BETRIEB.md „Logs ohne Personenbezug").
exec "$VENV/bin/uvicorn" gemeinsam_finanziert.app:app --port "$PORT" --no-access-log
