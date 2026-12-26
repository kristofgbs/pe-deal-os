#!/usr/bin/env bash
# PE Deal OS — start backend + frontend with one command (macOS / Linux)
set -e

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

LOGS="$ROOT/.logs"
mkdir -p "$LOGS"

# Local config: copy the example on first run. Never commit .env.
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
fi

# --- backend ---
cd "$ROOT/backend"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt
export MOCK_MODE=${MOCK_MODE:-true}
uvicorn main:app --host 127.0.0.1 --port 8000 > "$LOGS/backend.log" 2>&1 &
BACKEND_PID=$!
cd "$ROOT"

# --- frontend ---
# Pick a free port starting at 5173 so the printed URL is always the right one.
FRONTEND_PORT=$(backend/.venv/bin/python - <<'PY'
import socket
for port in range(5173, 5200):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        print(port)
        break
    except OSError:
        pass
    finally:
        s.close()
PY
)

cd "$ROOT/frontend"
if [ ! -d "node_modules" ]; then
  npm install
fi
npm run dev -- --port "$FRONTEND_PORT" > "$LOGS/frontend.log" 2>&1 &
FRONTEND_PID=$!
cd "$ROOT"

echo "PE Deal OS starting…"
echo "  backend : http://127.0.0.1:8000  (pid $BACKEND_PID)"
echo "  frontend: http://127.0.0.1:$FRONTEND_PORT  (pid $FRONTEND_PID)"
echo ""
echo "Open http://127.0.0.1:$FRONTEND_PORT in your browser."
echo "Logs:  $LOGS/backend.log   $LOGS/frontend.log"
echo "Stop:  kill $BACKEND_PID $FRONTEND_PID"
echo ""

wait
