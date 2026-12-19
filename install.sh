#!/usr/bin/env bash
# ============================================================
#  JobTuiner installer (macOS / Linux)
#  Run from the app folder:  bash install.sh
#  Creates .venv, installs all dependencies, wires the `jt` command.
# ============================================================
set -e
cd "$(dirname "$0")"
echo "JobTuiner installer (macOS/Linux)"
echo "--------------------------------------------"

PY=python3
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "ERROR: python3 not found. Install Python 3.12+ first (macOS: brew install python)."
  exit 1
fi
if [ ! -f pyproject.toml ] || [ ! -d jobtuiner ]; then
  echo "ERROR: install.sh must be run from inside the JobTuiner app folder"
  echo "       (it needs pyproject.toml and the jobtuiner/ package next to it)."
  exit 1
fi
if ! "$PY" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)'; then
  echo "ERROR: Python 3.12+ is required (found: $("$PY" --version 2>&1)). Please upgrade."
  exit 1
fi

if [ ! -d .venv ]; then
  echo "Creating virtual environment..."
  if ! "$PY" -m venv .venv 2>/dev/null; then
    echo "ERROR: could not create a venv. On Debian/Ubuntu install it with:"
    echo "       sudo apt install python3-venv python3-pip"
    exit 1
  fi
fi
echo "Installing dependencies - this downloads a few hundred MB and can take a while..."
.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/pip install -e .
touch .venv/.jt_ok

# global shim in ~/.local/bin (usually already on PATH)
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/jt" <<EOF
#!/usr/bin/env bash
exec "$(pwd)/.venv/bin/jt" "\$@"
EOF
chmod +x "$HOME/.local/bin/jt"
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) echo "NOTE: ~/.local/bin is not on your PATH. Add this to ~/.zshrc or ~/.bashrc:"
     echo '      export PATH="$HOME/.local/bin:$PATH"'
     ;;
esac

echo ""
echo "Health check:"
.venv/bin/python -m jobtuiner doctor || true
echo ""
echo "Done. Run:  jt   (open a NEW terminal if the shim is not found)"
