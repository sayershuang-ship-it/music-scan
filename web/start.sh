#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Music Scan Web UI ==="

# Install Python deps
if ! python3 -c "import fastapi, uvicorn, mutagen" &>/dev/null; then
  echo "Installing Python dependencies..."
  pip3 install -r requirements.txt
fi

# Build frontend if not already built or source changed
DIST="$SCRIPT_DIR/frontend/dist"
SRC="$SCRIPT_DIR/frontend/src"
if [ ! -d "$DIST" ] || [ "$SRC" -nt "$DIST" ]; then
  echo "Building frontend..."
  cd frontend
  if [ ! -d node_modules ]; then
    npm install
  fi
  npm run build
  cd ..
fi

# Start backend
echo ""
echo "Starting server at http://localhost:8000"
echo "Press Ctrl+C to stop"
echo ""

export MUSIC_ROOT="${MUSIC_ROOT:-/Volumes/Elements Music/MyMusic/Media/Music}"
export SCAN_REPORT="${SCAN_REPORT:-$SCRIPT_DIR/../scan_report.json}"

python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
