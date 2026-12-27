#!/data/data/com.termux/files/usr/bin/bash
# One-command setup & single-server launcher for running the CFAM Humblewood DM in Termux.
# Install Termux from F-Droid (the Play Store build is outdated).
set -e

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_DIR"

echo "=== CFAM Humblewood DM (Termux) ==="

# Install system packages if needed
if command -v pkg >/dev/null 2>&1; then
  MISSING=""
  command -v python >/dev/null 2>&1 || MISSING="$MISSING python"
  command -v node >/dev/null 2>&1 || MISSING="$MISSING nodejs-lts"
  if [ -n "$MISSING" ]; then
    echo "Installing Termux packages:$MISSING"
    pkg update -y && pkg install -y $MISSING rust binutils clang libffi
  fi
fi

# Prefer prebuilt Python packages in Termux when installing pydantic-core
if [ ! -f ".termux_deps_installed" ]; then
  echo "Installing lightweight Python runtime dependencies (no Piper/PyMuPDF)..."
  python -m pip install --upgrade pip wheel
  if command -v pkg >/dev/null 2>&1; then
    # Termux provides a prebuilt pydantic-core / cryptography wheel when available
    pkg install -y python-pydantic 2>/dev/null || true
  fi
  python -m pip install -r requirements-mobile.txt
  touch .termux_deps_installed
fi

# Ensure .env exists
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo ""
  echo "Created .env from .env.example."
  echo "Tip: paste your GEMINI_API_KEY in .env (or enter it in the Key popover inside the app)."
  echo ""
fi

# Build the frontend once so FastAPI serves everything from port 8000
if [ ! -f "ui/dist/index.html" ]; then
  echo "Building UI (this takes a couple minutes on a phone)..."
  (cd ui && npm install --no-audit --no-fund && npm run build)
fi

export HOST="${HOST:-127.0.0.1}"
export PORT="${PORT:-8000}"
export RELOAD=0

echo ""
echo "Starting single-server mode at http://${HOST}:${PORT}"
echo "Open that address in Chrome on your phone (uses browser voice fallback instead of Piper)."
echo ""
exec python app/run_server.py
