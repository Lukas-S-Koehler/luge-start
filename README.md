# Luge Start

Course project for **Device Development in Top-Class Sports** (MCI, WS2026). We synchronise a luge-start video (laptop camera, tracked marker) with IMU data (Xsens DOT) and show both in a Tkinter GUI. Assessed from a screen-recorded video, the source code and this Quick Start (submission via Sakai).

Context for humans and for Claude Code: start with [`CLAUDE.md`](CLAUDE.md).

## Quick Start (no sensor, no camera needed)
Needs **Python 3.10** with Tkinter (python.org installers include it). Tested on Windows 11 and macOS.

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

**Real example data:** a real start recorded with the official set-up is in the Sakai submission zip (`official_15`, not in git because it shows people). Copy the folder next to `main.py` and run `python main.py official_15` (it is a saved bundle: video, IMU, tracking, sync and marks), or use **Open recording...** on a raw recording folder (`<name>.mp4`, `<name>.mp4.times.csv`, `<name>_imu.csv`).

The synthetic example contains no people (a marker moving like a start, an IMU file derived from the same motion, IMU clock 0.40 s ahead of the video). Rebuild it with `python tools/make_sample.py`.

## Using the app (2 minutes)
1. **Measurement tab, Open recording...** (or **Open bundle...**): the marker is tracked in every frame (ArUco marker 42, OpenCV). The info line shows video length, fps, the share of frames with the marker and the IMU rate.
2. **Synchronise**: the IMU time axis is shifted onto the video clock. The green badge shows the offset and the method. **Manual sync** (click the same moment in the marker and the IMU plot) is the fallback.
3. The four plots, on one time axis after the sync. **One coordinate system for both sensors:** x = direction of travel (set by the final push), up = positive. The camera's image axes (x right, y down) are flipped to match, and the IMU is rotated to match.
   - **a x-z** (M1): sled acceleration along the direction of travel (a_x) and up (a_z), gravity removed. Pale = raw (wheel vibration), bold = 3 Hz low-pass.
   - **alpha** (M1): pitch angle of the IMU, which sits on the sprung seat; its level is the mounting tilt.
   - **omega** (M1): pitch rate measured by the gyroscope (gyro offset removed).
   - **marker x, y** (M2): position from the start in pixels, x along the direction of travel, y up (the IMU's z). Grey bands = marker lost (motion blur in the fast push).
   - Vertical lines: automatic landmarks (movement start, **max extension** = furthest point back before the push, peak speed).
4. **Synchronised video** (O1), left of the plots: play, step, slider; the orange line in every plot is the frame shown; click a plot to jump the video there.
5. **Analysis tab** (O3-O5): full video player synchronised with the plots, a **start summary** (rocking phase, pull-back at max extension, push acceleration and the speed it adds, measured by the IMU because the camera loses the marker in the push) (slider, play, step, click a plot to jump; a vertical line shows the current frame), three plots along the direction of travel (position, velocity, and acceleration from video and IMU on top of each other, with their agreement r: the visible check of the sync), markers (add at cursor, rename, delete; saved with the data), **Save bundle** / **Open bundle** (one folder with video, IMU, tracking, sync and marks), **Compare...** two starts aligned on the max-extension landmark. "Advanced" has the marker size (gives metres instead of pixels) and extra plots (alpha, omega).

## How the synchronisation works
IMU and camera have separate clocks, so one time offset is unknown. The marker x gives the sled acceleration in the video (x differentiated twice); the IMU measures the same acceleration along its forward axis. Both are low-passed at 2 Hz (the rocking is about 0.3-1 Hz, wheel vibration is far above), and the time shift with the highest correlation wins. It is a pure time shift: the signals are not changed. The rocking phase before the push is enough, so the sync works although the marker is lost in the fast push. The IMU forward axis is found automatically (on the official set-up the sensor's -y points forward); the IMU is then shown in the sled frame. Result on 10 official takes: all GOOD, correlation 0.95-1.00, offsets -0.03 to -0.13 s. If the correlation is doubtful, the app falls back to the event method (max extension in both signals) and finally to manual sync. Details and evidence: [`docs/decisions.md`](docs/decisions.md).

## Results on the official takes
Ten starts recorded with the official set-up (two laptops). `python tools/results_report.py data/ --out docs/results` rebuilds the figures.

![Synchronisation on every take](docs/results/sync_all_takes.png)
![Offset and correlation per take](docs/results/sync_summary.png)

More: [`correlation_curve.png`](docs/results/correlation_curve.png) (one clear best shift), [`pitch_filter.png`](docs/results/pitch_filter.png) (why alpha needs a long filter time constant), [`tracking_coverage.png`](docs/results/tracking_coverage.png) (where the marker is lost), [`summary.csv`](docs/results/summary.csv).

## Known limits
- The marker is lost by motion blur in the fastest part of the push; velocity and video acceleration are not drawn inside a grey band, the position there is interpolated. A camera with shorter exposure or higher frame rate would close the gap.
- Units are pixels unless the printed marker size is entered (valid for motion parallel to the image plane).
- Pose estimation (O6) is not implemented.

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
reference/         lecturers' sync demo
docs/              requirements tracker, architecture, decisions (with real-data findings), AI use log, results/, archive/
```

## Status
See [`docs/requirements-tracker.md`](docs/requirements-tracker.md) (every requirement with its evidence) and [`docs/architecture.md`](docs/architecture.md).

## Team
Lukas Köhler, Samuel Marxer (MCI Innsbruck, WS2026). Lecturers and client: Bernhard Hollaus, Martin Nocker.

## Third-party code and sources
See [`docs/references.md`](docs/references.md). Course starter: notebooks and sync demo from the lecturers' `mci-luge-start` repository.

