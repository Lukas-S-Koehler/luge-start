# Luge Start

Course project for **Device Development in Top-Class Sports** (MCI, WS2026). We synchronise a luge-start video (laptop camera, tracked marker) with IMU data (Xsens DOT) and show both in a Tkinter GUI. Assessed in a Factory Acceptance Test on **10 Dec 2026**.

Context for humans and for Claude Code: start with [`CLAUDE.md`](CLAUDE.md).

## Quick start
Needs **Python 3.10** (not newer: the Movella DOT SDK wheel only exists for 3.7-3.10) with Tkinter. After creating the venv, install the SDK wheel from the DOT PC SDK folder, e.g. `pip install "C:\Program Files\Movella\DOT PC SDK 2023.6\SDK Files\Python\x64\movelladot_pc_sdk-2023.6.0-cp310-none-win_amd64.whl"`, and use `numpy<2`.

```bash
git clone <repo-url> luge-start && cd luge-start
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

**Windows (PowerShell):** `python3` usually does not exist there (it is a Microsoft Store stub). Use `py` or `python`:

```powershell
git clone <repo-url> luge-start; cd luge-start
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

- If `python`/`py` is not found, install Python 3.10+ from python.org, tick "Add python.exe to PATH", open a new terminal.
- If `python` opens the Microsoft Store, switch off the "python.exe" and "python3.exe" entries in Settings â†’ Apps â†’ Advanced app settings â†’ App execution aliases.
- If `activate` is blocked by the execution policy, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

Tkinter check: `python -c "import tkinter"`. If it fails: macOS Homebrew `brew install python-tk`, Debian/Ubuntu `sudo apt install python3-tk`; the python.org installers for macOS and Windows include it.

Recordings are not in git. Copy the team's video and IMU files from the shared Drive folder into `data/` (see `data/README.md`).

Course starter notebooks: `jupyter lab` and open `notebooks/`.

**One-time, first person only:** `mkdir -p .claude && mv claude-commands .claude/commands`, then commit. This activates the Claude Code slash commands `/explain`, `/quiz`, `/status`, `/review-drill` for everyone (they were placed in `claude-commands/` because the tool that created this repo cannot write to `.claude/`).

## Project structure
```
main.py            entry point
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

