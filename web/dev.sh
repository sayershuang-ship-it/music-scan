#!/usr/bin/env bash
# Development mode: backend + frontend dev server with HMR
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if ! python3 -c "import fastapi, uvicorn, mutagen" &>/dev/null; then
  echo "Installing Python dependencies..."
  pip3 install -r requirements.txt
fi

if [ ! -d frontend/node_modules ]; then
  echo "Installing npm dependencies..."
  cd frontend && npm install && cd ..
fi

export MUSIC_ROOT="${MUSIC_ROOT:-/Volumes/Elements Music/MyMusic/Media/Music}"
export SCAN_REPORT="${SCAN_REPORT:-$SCRIPT_DIR/../scan_report.json}"

echo "Starting backend on :8000 and frontend dev server on :5173"
echo "Open http://localhost:5173 in your browser"
echo ""

# Start backend in background
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!

# Start frontend dev server
cd frontend && npm run dev

# Cleanup
kill $BACKEND_PID 2>/dev/null || true
