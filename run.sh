#!/usr/bin/env sh
# Creates .venv on first run, installs the core requirements, opens the app on the example bundle.
# The pinned packages (numpy 1.26, scipy 1.15) have ready-made wheels for Python 3.10-3.12 only;
# with a newer Python pip tries to compile scipy and fails, so pick a supported version.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
    PY=""
    for candidate in python3.12 python3.11 python3.10 python3; do
        if command -v "$candidate" >/dev/null 2>&1 &&
           "$candidate" -c 'import sys, tkinter; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 12)))' 2>/dev/null; then
            PY="$candidate"; break
        fi
    done
    if [ -z "$PY" ]; then
        echo "Need Python 3.10, 3.11 or 3.12 with tkinter (found: $(python3 --version 2>&1))."
        echo "macOS: install Python 3.12 from python.org, or: brew install python@3.12 python-tk@3.12"
        exit 1
    fi
    echo "Creating virtual environment with $($PY --version)..."
    "$PY" -m venv .venv || { echo "Could not create .venv."; exit 1; }
    .venv/bin/python -m pip install -r requirements.txt || { rm -rf .venv; exit 1; }
fi
exec .venv/bin/python main.py samples/synthetic_start
