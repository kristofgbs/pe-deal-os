#!/usr/bin/env bash
# PE Deal OS — one-command start (macOS / Linux).
# Needs Python 3.11+ only. Node.js is used only to rebuild the bundled web interface.
set -e

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3.11+ is required. Install it from https://www.python.org/downloads/ and run ./start.sh again."
  exit 1
fi

if [ ! -d "$ROOT/backend/.venv" ]; then
  echo "Setting up the Python environment (first run only)…"
  python3 -m venv "$ROOT/backend/.venv"
fi
VENV_PY="$ROOT/backend/.venv/bin/python"

# Install/refresh dependencies only when requirements.txt changed.
REQ_HASH="$("$VENV_PY" -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$ROOT/backend/requirements.txt")"
if [ ! -f "$ROOT/backend/.venv/.requirements.sha256" ] || [ "$(cat "$ROOT/backend/.venv/.requirements.sha256")" != "$REQ_HASH" ]; then
  echo "Installing dependencies…"
  "$VENV_PY" -m pip install -q --disable-pip-version-check -r "$ROOT/backend/requirements.txt"
  echo "$REQ_HASH" > "$ROOT/backend/.venv/.requirements.sha256"
fi

# The web interface ships prebuilt in frontend/dist. Rebuild only if it is missing
# (needs Node.js) or when explicitly requested: REBUILD_UI=1 ./start.sh
if [ ! -f "$ROOT/frontend/dist/index.html" ] || [ "${REBUILD_UI:-0}" = "1" ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "Building the web interface…"
    (cd "$ROOT/frontend" && npm install --silent && npm run build)
  elif [ ! -f "$ROOT/frontend/dist/index.html" ]; then
    echo "frontend/dist is missing and npm is not installed. Install Node.js 18+ and run ./start.sh again."
    exit 1
  fi
fi

exec "$VENV_PY" "$ROOT/backend/run.py"
