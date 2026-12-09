#!/usr/bin/env sh
# Creates .venv on first run, installs the core requirements, opens the app on the example bundle.
# requirements.txt is pinned for Python 3.10-3.12 (tested on Windows); newer Python uses
# requirements-py313.txt (the versions we run on macOS with Python 3.14).
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
    PY=""
    for candidate in python3.12 python3.11 python3.10 python3; do
        if command -v "$candidate" >/dev/null 2>&1 &&
           "$candidate" -c 'import sys, tkinter; sys.exit(sys.version_info[:2] < (3, 10))' 2>/dev/null; then
            PY="$candidate"; break
        fi
    done
    if [ -z "$PY" ]; then
        echo "Need Python 3.10 or newer with tkinter (found: $(python3 --version 2>&1))."
        exit 1
    fi
    REQ=requirements.txt
    "$PY" -c 'import sys; sys.exit(sys.version_info[:2] <= (3, 12))' && REQ=requirements-py313.txt
    echo "Creating virtual environment with $($PY --version), installing $REQ ..."
    "$PY" -m venv .venv || { echo "Could not create .venv."; exit 1; }
    .venv/bin/python -m pip install -r "$REQ" || { rm -rf .venv; exit 1; }
fi
exec .venv/bin/python main.py samples/synthetic_start
