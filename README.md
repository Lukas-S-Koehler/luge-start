# Luge Start

Course project for **Device Development in Top-Class Sports** (MCI, WS2026). We synchronise a luge-start video (laptop camera, tracked marker) with IMU data (Xsens DOT) and show both in a Tkinter GUI. Assessed from a screen-recorded video, the source code and this Quick Start (submission via Sakai).

Context for humans and for Claude Code: start with [`CLAUDE.md`](CLAUDE.md).

## Quick Start (no sensor, no camera needed)
Needs **Python 3.10** with Tkinter (python.org installers include it). Tested on Windows 11.

**Windows:** double-click `run.bat` (or run it in a terminal). On first run it creates `.venv`, installs `requirements.txt` and opens the app on the example recording in `samples/synthetic_start`.

**Linux / macOS:** `./run.sh` does the same (needs `python3` with venv and tkinter; Debian/Ubuntu: `sudo apt install python3-tk`, macOS Homebrew: `brew install python-tk`).

**By hand:**
```powershell
git clone https://github.com/Lukas-S-Koehler/luge-start.git
cd luge-start
py -3.10 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py samples/synthetic_start
```
(Linux/macOS: `python3 -m venv .venv && . .venv/bin/activate`, the rest is the same.) Without the folder argument the app opens empty; use **Open bundle** in the Measurement tab and pick `samples/synthetic_start`.

**What you see:** the Measurement tab shows the IMU (acceleration, angular rate, x-z acceleration, pitch) and the tracked marker position on one time axis, with the sync badge (green GOOD, offset -0.40 s). The Analysis tab has the video player: slider, play/pause, step by frame, a cursor in every plot, markers (add, rename, delete), "Compare..." and Save/Open bundle.

The example is **synthetic** (a marker moving like a start, an IMU file derived from the same motion, IMU clock 0.40 s ahead of the video). It contains no people. Rebuild it with `python tools/make_sample.py`. Real recordings stay out of git (they show people); see `data/README.md`.

**Recording with an Xsens DOT and a webcam (optional, Windows only):** install the Movella DOT PC SDK wheel into the venv, see `requirements-record.txt`. The wheel exists only for Python 3.7 to 3.10 and needs `numpy<2`, which `requirements.txt` already pins.

Troubleshooting: if `python` is not found, install Python 3.10 from python.org and tick "Add python.exe to PATH". If `python` opens the Microsoft Store, switch off the python.exe and python3.exe entries in Settings > Apps > Advanced app settings > App execution aliases. If `activate` is blocked, run once `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. Tkinter check: `python -c "import tkinter"`.

Tests (pytest is in `requirements.txt`): `python -m pytest -q`.

Course starter notebooks (optional): `pip install -r requirements-dev.txt`, then `jupyter lab` and open `notebooks/`.

## Project structure
```
main.py            entry point (python main.py [bundle_folder])
run.bat / run.sh   create the venv, install, open the example
samples/           committed synthetic example bundle (tools/make_sample.py builds it)
lugestart/         io/ (IMU csv), vision/ (tracker), sync/ (events, offset), record/ (webcam, Xsens SDK), gui/ (see docs/architecture.md)
notebooks/         starter notebooks and experiments
data/              local recordings (git-ignored)
reference/         lecturers' sync demo and start photo
docs/              requirements, architecture, decisions, submission checklist, logs
```

## Status
See [`docs/requirements-tracker.md`](docs/requirements-tracker.md) and [`docs/mvp-plan.md`](docs/mvp-plan.md).

## Team
`[CONFIRM]` names and who owns which module (also in `docs/requirements-tracker.md`).

## Third-party code and sources
See [`docs/references.md`](docs/references.md). Course starter: notebooks and sync demo from the lecturers' `mci-luge-start` repository.

