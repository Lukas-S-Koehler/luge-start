#!/usr/bin/env sh
# Creates .venv on first run, installs the core requirements, opens the app on the example bundle.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv || { echo "Could not create .venv (need python3 with venv and tkinter)."; exit 1; }
    .venv/bin/python -m pip install -r requirements.txt || exit 1
fi
exec .venv/bin/python main.py samples/synthetic_start
