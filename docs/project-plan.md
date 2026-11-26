# Project plan: Luge Start (video + IMU, synchronised, analysed)

Status: proposal v1, 26 Nov 2026, written from the audit of the repo and the 9 recordings in `data/`, the course brief, and the lecturers' announcement of the video submission. Items marked `[CONFIRM]` need an answer from the lecturers or a measurement. Targets marked *(proposed)* are ours, not the lecturers'.

**Implementation marks (checked against the code on 26 Nov 2026):** `[DONE]` implemented and covered by a test or used in the app; `[PARTIAL]` exists but does not yet meet the plan; `[TODO]` not started. The package restructure of section 4 is done for the existing code (no behaviour change); 46 tests pass.

## 1. What we are building and for whom

**Deliverable (graded):** a screen-recorded video of the app, the complete source in a Git repo, and a Quick Start with example data. The lecturers (Hollaus, Nocker) install it from our instructions and judge the requirements M1 to M4 (78 %) and the optionals O1 to O7.

**Product in one sentence:** a desktop app that records or loads a webcam video of a luge start (marker on the sled/athlete) and an Xsens DOT IMU recording, aligns the two clocks, and lets a coach inspect the start with synchronised signals, a video player, markers, and pose analysis.

**Target setup (decided 26 Nov):** our own setup: Windows, Python 3.10, our Xsens DOT, our webcam. The app must also open the shipped sample data with no sensor. Support for other machines is best effort.

**Users:** the *grader* (installs on an unknown machine, no sensor, wants to see every requirement in minutes) and the *coach/athlete* (records a start, wants to review it). The grader is the harder constraint. Design for them first.

### Requirements (weights from the course brief)
| ID | Requirement | Weight | Implemented |
|---|---|---|---|
| M1 | IMU measures the start movement, a_x-z (acceleration) and omega_x-z (angular rate) in the x-z plane (brief slide, 26 Nov: it is acceleration a, not an angle alpha; the pitch panel is an extra) | 30 % | [PARTIAL] raw acc and gyro load and plot; pitch angle alpha and gyro-y omega (x-z) are plotted in the Measurement tab; gravity removal and low-pass exist in `imu/processing.py` (synthetic tests only, not yet plotted); axis signs unchecked on a real tilt |
| M2 | Camera and marker measure the start movement, x and y | 30 % | [PARTIAL] **first take with the new protocol, `s2_1` (26 Nov): marker found in 93 % of frames, 18 s for a 15 s clip (real-time target met), gap only during the final push;** x, y in px tracked; ROI search and per-frame quality (size, method) implemented, but on the 9 old desk recordings still weak (10 to 85 % found, mean about 51 %) and slow (0.04 to 0.19x real time), no metres. Revisit after the S1 takes (see 5.2) |
| M3 | Synchronise the two measurements | 9 % | [PARTIAL] **real take `s2_1` (26 Nov): max-extension video 6.56 s, IMU 6.75 s, offset -0.19 s, correlation -0.21 s, GOOD within 21 ms (under one frame); 1 of the 4-of-5 takes needed;** offset + shift and a correlation cross-check with a good/doubtful quality (shown in the status line) work on synthetic data, not on real recordings |
| M4 | GUI with a measurement tab showing the synchronised signals | 9 % | [DONE] tab loads, records, syncs, plots 4 stacked panels (acc, gyro, alpha/omega, marker) with a green/amber sync quality badge |
| O1 | Synchronised video in the measurement tab | 8 % | [PARTIAL] synchronised player (video + cursor in all plots) is in the Analysis tab (`gui/analysis.py`, smoke-tested on a synthetic bundle); live view while recording in the Measurement tab; not embedded in the Measurement tab itself `[CONFIRM]` whether that matters |
| O2 | Save button: video and signals in a unique form | 8 % or 6 % `[CONFIRM]` | [PARTIAL] recording saves video + IMU csv + frame times to `data/<name>/`; bundle read/write in `io/bundle.py` (round-trip tests), "Save bundle" and "Open bundle" buttons in the Measurement tab (smoke-tested on a real recording) |
| O3 | Markers in the signals (e.g. "1st push"), saved with the data | 6 % | [DONE] add at cursor, rename, delete, drawn in all plots, saved in `annotations.json` (GUI smoke-tested; not yet tried by hand on a real recording) |
| O4 | Analysis tab: save, load, visualise measurements | 8 % | [PARTIAL] Analysis tab shows 5 stacked plots on the video clock, Open/Save bundle buttons; legacy folders load via "Open previous recording"; "Compare..." window overlays any signal of two bundles aligned on the sync landmark (`analysis/compare.py`, `gui/compare.py`; smoke-tested on synthetic data) |
| O5 | Video player: jump to frame, vertical line in the signals | 8 % | [DONE] slider, play/pause (0.25x to 1x), step by frame, click or drag in a plot, pick a marker; one cursor in video and all plots (`gui/analysis.py`, `vision/video.py`) |
| O6 | Pose estimation in the analysis tab | 8 % | [TODO] |
| O7 | Own ideas, agree with the lecturers first | `[CONFIRM]` | [TODO] |

**Scoring (answer from the team, 26 Nov):** the optionals are capped at 100 % in total, going beyond is allowed but gains nothing. The safe target is to *reach 100 %*, not to build everything. Musts give 78 %, so we need about 22 % from optionals, and we should take a margin: O1 + O4 + O5 (24 %) form one coherent Analysis tab and reach 102 %; O3 and O2 add safety if a Must item is judged partly. O6 and O7 are only for spare time.

Note that M1 and M2 are 60 % together and are *measurements*: the quality, units and plausibility of the curves count, not just that a plot appears.

## 2. Where we stand (audit, 26 Nov)
Good (all `[DONE]`): sensible module split, onboard 120 Hz IMU recording with BLE export, per-frame camera timestamps, both IMU CSV layouts load, readable error messages, 15 passing tests.
Not good, in order of damage:
1. **Sync does not work on real data.** Max-extension finds no event in 9 of 9 recordings. Still-phase onset and settle disagree by seconds on the same recording. Nothing tells the user the result is doubtful.
2. **Tracking is weak and slow.** Marker found in 10 to 85 % of frames; 40 to 142 s of compute per 7.5 s clip (measured 26 Nov, after the ROI rewrite, on the old desk recordings).
3. **No analysis layer.** Plots show raw pixels and raw IMU. No velocity, no metres, no video playback, no cursor, no markers, no saving, empty Analysis tab.
4. **Not runnable by a stranger.** No sample data, unpinned dependencies, README placeholders, Windows-only recording entangled with the SDK, machine files in `data/`.
5. **The sync method assumes a full luge start in view**, which we have never recorded. All our data are desk-scale tests.

## 3. Design principles (what "robust" means here)
1. **Measure, don't assume.** Every number the app shows has a unit and a source. Anything unknown is read from data and written to `docs/decisions.md`.
2. **A wrong answer must look wrong.** Every automatic result (marker track, sync, event) carries a quality score and the GUI shows it. The user can always override by hand.
3. **Protocol beats algorithm.** A recording procedure that guarantees the sync landmark (a clear pull-back to maximum extension and push) is worth more than a clever detector for sloppy recordings (section 5.3).
4. **Offline path first-class.** Open recording, synchronise, analyse must work with no sensor, no SDK, no camera. Recording is an extra.
5. **One recording = one self-describing bundle** (section 6). The app never depends on loose files or machine state.
6. **Process once, cache.** Tracking and pose run once per recording and are stored; reopening is instant.
7. **Thin GUI, tested core.** All maths in plain modules tested without Tk. The GUI only wires and draws.
8. **Everyone understands everything.** Understanding routine stays (`/explain`, `/quiz`, understanding log); AI use is logged.

## 4. Architecture

Current state `[PARTIAL]`: package layout `[DONE]` for existing code: `models.py` (MarkerTrack, ImuRecording, Event, SyncResult; Annotation and Recording added), `io/imu_csv.py`, `io/bundle.py`, `vision/tracker.py`, `sync/events.py`, `sync/estimate.py` (offset, shift, correlation cross-check `check_sync`), `sync/signals.py`, `record/webcam.py`, `record/imu_recorder.py`, `gui/app.py` (still one file). `vision/video.py`, `imu/processing.py`, `analysis/kinematics.py` and `gui/analysis.py` (Analysis tab) are `[DONE]`. Not started: `vision/pose.py`, the further `gui/` split into panels. Tkinter is confined to `gui/`, the camera and Xsens SDK to `record/` (the tracker only reads video files); the queue-and-poll worker pattern is in use.

```
lugestart/
  models.py        data contracts (dataclasses): MarkerTrack, ImuRecording, Event, SyncResult, Annotation, Recording
  io/
    imu_csv.py     Xsens CSV (phone + SDK layouts) -> ImuRecording
    bundle.py      read/write a recording bundle (section 6), schema version, migration
  vision/
    tracker.py     ArUco tracking: ROI search, fallbacks, quality per frame
    pose.py        pose estimation (O6), cached
    video.py       frame access by index/time (seek, cache), frame times
  imu/
    processing.py  gravity removal, orientation/pitch angle, filtering, derived signals
  sync/
    signals.py     comparable signals from video and IMU (speed, activity)
    estimate.py    offset (and optional clock-rate) estimate + quality
    events.py      manual and detected events (onset, settle, max extension, optional shake)
  analysis/
    kinematics.py  x,y -> velocity, acceleration, metres (via marker size), smoothing
  record/          (optional extra, Windows) webcam.py, imu_recorder.py (Xsens SDK)
  gui/
    app.py         window, tabs, session
    measurement.py record and live view
    analysis.py    player, plots, markers, pose
    widgets.py     plot panel with shared cursor, video panel, quality badge
tests/             unit (synthetic) + regression (committed sample bundle)
samples/           small committed example bundles
docs/
```
Rules: only `gui/` imports Tkinter; only `record/` imports the Xsens SDK or touches the camera device; `io/` and below never import `gui/`. A `Session` object in `gui/app.py` holds the loaded `Recording` and notifies panels, so the player cursor, plots, markers and pose stay consistent. Long jobs run in worker threads and report through the existing queue-and-poll pattern.

## 5. The core technical decisions

### 5.1 IMU (M1)
- `[DONE]` Load both export layouts, drop the all-zero startup row, units constants (`imu.py`, `tests/test_imu.py`). Raw values are kept untouched; derived signals live in `imu/processing.py` `[DONE]` (module + synthetic tests; alpha and omega shown in the GUI).
- `[DONE]` Onboard 120 Hz recording with BLE export from the Xsens DOT (`imu_recorder.py`, Windows + SDK).
- **alpha and omega in x-z:** most plausible reading is the *pitch angle* alpha and *angular rate* omega about the axis that tilts in the x-z plane. We show: angular rate about each axis, orientation from the sensor's Euler angles (check against integrating gyro), and linear acceleration with gravity removed. `[PARTIAL]` (pitch by complementary filter, gravity-removed x-z acceleration and zero-phase low-pass exist; Euler cross-check, GUI plots and axis-sign check on a real tilt are still open). Ask the lecturers to confirm the meaning (`[CONFIRM]`, question 1) and put the sensor axis definition with a sketch in `decisions.md`.
- Never integrate acceleration to position (drifts). Integrating over a few seconds is allowed only for the *shape* of a velocity-like signal.
- Units: acceleration m/s^2 and angular rate deg/s are consistent with the data and the manual; confirm once from the manual page and record it.

### 5.2 Video tracking (M2)
- **Marker:** `[DONE]` ArUco `DICT_6X6_250`, ID 42 (starter notebook 01), detector tuned for motion blur (`make_detector`), fallback chain CLAHE / 2x upscale / sharpen (`find_marker_centre`). `[TODO]` Measure the printed marker side length in mm and store it: it gives a pixel-to-metre scale near the marker plane.
- **Speed:** `[TODO]` (currently every frame is searched in full, up to four passes). Detect on the full frame only when the marker is lost; otherwise search a region around the last position (typically 5 to 10 times faster), and fall back to the existing CLAHE / upscale / sharpen chain. Target: a 15 s clip tracks in under 15 s *(proposed)*.
  `[PARTIAL]` ROI search and the fallback chain are implemented (`track_marker`), but the benchmark on the 9 desk recordings (26 Nov) shows no gain: 0.04 to 0.19x real time, because lost frames re-run the full-frame chain. **Deferred decision (26 Nov):** those recordings predate the recording protocol, so tune only after the S1 takes exist. Revisit trigger: if on S1 the found rate is below 95 % or a clip takes longer than real time, limit the heavy fallbacks to every few lost frames and widen the ROI by prediction.
- **Quality:** `[DONE]` (`size_px`, `method`, `found` on `MarkerTrack`; saved in `track.csv`, not yet shown in the GUI). Per frame store `found`, detection method, and marker size in px. Gaps are NaN in the raw track; a separate smoothed/interpolated track is used for analysis and is clearly labelled.
- **Camera set-up that the tracker needs** `[PARTIAL]`: `open_camera` sets MJPG, 1280x720, 60 fps requested, optional short manual exposure, `record_webcam` writes real per-frame times to `<video>.times.csv` and `track_marker` uses them; a camera-and-marker preview exists (`preview_camera`). Still to decide by measurement, `decisions.md` D3): fixed tripod, side view, marker large enough (measure the smallest detected size), 60 fps if the camera delivers it, short exposure if light allows, per-frame timestamps always.
- Pixels remain the primary unit; metres are shown when the marker size is known and the motion is roughly parallel to the image plane (state the limitation).

### 5.3 Synchronisation (M3), the part that must be redesigned
**Decision (26 Nov, from the team):** the primary sync landmark is the one the lecturers intended: the **static point at maximum extension**, the instant mid-start where the athlete is pushed furthest back, position is at its extreme and velocity crosses zero. It is visible in both signals (marker x(t) has a turning point; the IMU velocity-like signal crosses zero). It is the key goal of M3 and stays the primary method.

`[PARTIAL]` What exists: a correlation cross-check of marker speed vs IMU angular-rate magnitude that marks the sync *good* or *doubtful* (`check_sync`, point 3 and 4 below, synthetic tests), max-extension events and still-phase onset/settle events in video and IMU (`events.py`), offset and `shift_imu` (`estimate.py`), automatic axis/sign flip retry and a still-phase fallback in the GUI. All of it is tested on synthetic data only. On our 9 desk recordings no max-extension event was found, because those recordings contain no start-like pull-back and push. That is a data problem as much as an algorithm problem, so:

1. **Recordings that contain the landmark.** Every take must include a clear start-like movement: pull back to a visible extreme, then push. The existing "HOLD STILL" countdown stays, so a still phase before the movement gives a second landmark (onset). A short sync shake before the movement is an optional extra landmark when the movement itself is weak.
2. **Robust max-extension detection** in both signals: marker x smoothed (gaps filled, quality-weighted), IMU velocity-like signal from the high-passed acceleration along the movement axis; the movement axis and direction are auto-detected from the data (largest variance), not set by the user. Report the extreme time with an uncertainty (width of the flat region).
3. **Cross-correlation of comparable signals as refinement and cross-check:** video marker speed vs IMU activity (angular-rate magnitude), resample to a common rate, find the lag within a plausible window around the landmark offset. If it agrees with the landmark offset within about 1 video frame the sync is *good*; if not, *doubtful*.
4. **Quality and cross-checks.** The result carries a confidence: landmark agreement (max extension, onset, settle must give the same offset within about 1 video frame), correlation peak height and margin over the second-best lag. Disagreement marks the sync *doubtful* in the GUI. With two or more good landmarks the app can fit a clock-rate ratio and report drift; if negligible it stays a pure time shift.

**Manual override (also gives us O3)** `[DONE]` (26 Nov: "Manual sync" button, click the landmark in the marker plot, then in an IMU plot; `sync.estimate.manual_sync`, blue MANUAL badge, test + GUI smoke test): the user clicks the same landmark (for example the maximum extension) in the IMU plot and in the video/marker plot, and the offset is computed from the pair. Always-available fallback, part of the demo.

**Accuracy target:** the landmark in video and IMU aligned within one video frame (about 33 ms at 30 fps, 17 ms at 60 fps) *(proposed)*. The honest accuracy limit is the video frame interval; say so in the video.

**Independent validation ("how do you know it is right?"):** after sync, the marker's *acceleration* (second derivative of position, in m/s^2) is overlaid on the IMU acceleration in the same axis. If they line up, the sync is right. Also a strong visual for the video.

### 5.4 Pose estimation (O6) `[TODO]`
MediaPipe Pose (or similar) on the stored video, results cached in the bundle, joint angles (e.g. trunk, hip, knee, elbow) plotted over time with the shared cursor and skeleton drawn on the frame. Needs lecturer confirmation that a ready-made library is allowed if referenced (`[CONFIRM]`, question 6) and a dependency decision (it is large). Build last, behind an optional extra.

## 6. Data: the recording bundle (O2, O4)
`[PARTIAL]` Today a recording is a legacy folder `data/<name>/` with `<name>.mp4`, `<name>.mp4.times.csv` and `<name>_imu.csv`, which the app can open. `meta.json`, `track.csv`, `sync.json`, `annotations.json` and schema versioning are `[DONE]` in `io/bundle.py` (`save_bundle`, `load_bundle`, round-trip tests); `pose.json`, the Save/Open buttons are `[DONE]`; `pose.json` and the automatic upgrade of legacy folders on open are `[TODO]`.

One folder, self-describing, versioned:
```
<name>/
  meta.json        schema_version, created, operator, notes, camera {index, fps_measured, resolution},
                   marker {id, size_mm}, imu {name, address, rate_hz, axes note, units}, software version
  video.mp4        (mp4v/H.264 as recorded)
  frame_times.csv  one capture time per frame (s)
  imu.csv          raw Xsens export, untouched
  track.csv        t_s, x_px, y_px, found, size_px (cached tracking)
  sync.json        offset_s, method, confidence, landmarks, clock_ratio, manual flag
  annotations.json markers: [{t_s, label, source}] on the video clock
  pose.json        (optional) per-frame keypoints and joint angles
```
Rules: raw files are never modified; everything derived can be regenerated; `schema_version` is checked on load with a clear message; the Save button writes the whole bundle (this *is* the "unique form"); legacy folders `data/<name>/<name>.mp4 + _imu.csv` are still readable and upgraded on open. Unit tests round-trip a bundle.

## 7. GUI plan (M4, O1, O3, O4, O5)
`[PARTIAL]` Implemented in `gui.py`: two tabs; Measurement tab with open previous recording, load IMU, load video, Synchronise, camera check, record IMU + webcam (duration, camera index, IMU address memory, name, short exposure), live view with countdown, status line with error colouring, worker threads with queue polling, three stacked plots (acceleration, angular rate, marker px) with the sync line. Not implemented: Analysis tab content (a one-line placeholder), video player and cursor, annotations, save/load bundle, compare, pose, manual sync override, advanced popover.


**Measurement tab** (record + live) `[PARTIAL]`: camera check, IMU connect, hold/GO countdown (optional shake), record, export, auto-track, auto-sync, status. Only enabled if the SDK/camera exist; otherwise it explains what is missing and points to Analysis.

**Analysis tab** `[TODO]` (the grader's main stage), one window, one shared time cursor:
- **Left:** video panel with marker overlay (position trail, found/lost colour) and later the pose skeleton. Frame slider, play/pause, step ±1 frame, speed, click a plot to jump (O5, O1).
- **Right:** stacked plots on the *video timeline* after sync: marker x/y (px or m), marker speed, IMU acceleration, IMU angular rate (x-z focus), pitch angle. Vertical cursor in all plots follows the player (O5); the sync landmarks are drawn; annotation markers drawn and editable (O3: add at cursor, rename, delete).
- **Top bar:** open / save bundle (O2, O4), sync status badge (good / doubtful / manual) with offset and confidence, axis and flip options moved to an "advanced" popover with auto-detection as default.
- **Compare (O4):** load a second recording and overlay one signal from each to compare two starts (a natural coach use case; also the "own idea" candidate for O7, to be agreed).

Usability rules: every failure goes to the status line with the next action; nothing blocks the Tk thread; buttons that cannot work say why.

## 8. Quality, testing and packaging
`[PARTIAL]` 15 synthetic unit tests pass (`tests/test_imu.py`, `test_sync.py`, `test_video_tracking.py`). Regression sample (synthetic) and bundle round-trip tests `[DONE]`. Not started: failure-case tests, CI run, pinned and split requirements (`requirements.txt` is a single unpinned file incl. jupyterlab and pytest), `run.bat` / `run.sh`, `.gitattributes`, clean-machine test. `.gitignore` already keeps `data/*`, media, csv and `imu_addresses.json` out of git (no sample-data exception yet).

- **Tests:** keep the synthetic unit tests; add (a) a committed *regression sample* (short real clip + IMU, see section 9) with expected sync offset and tracking rate, (b) bundle round-trip, (c) both CSV layouts, (d) failure cases (marker never seen, short file, wrong columns, no sync landmark). CI (GitHub Actions) runs the core tests on Windows and Linux headless.
- **Dependencies:** pin versions for the supported Python. Split `requirements.txt` (core: numpy, scipy, pandas, matplotlib, pillow, opencv-contrib) from `requirements-record.txt` (Xsens SDK wheel instructions, Windows) and `requirements-pose.txt` (MediaPipe). Decide the single supported Python (3.10 because of the SDK; the core should also run on 3.11/3.12, verified in CI) and write it in the README.
- **Launchers:** `[DONE]` (26 Nov) `run.bat` and `run.sh` create the venv, install the core requirements and open the app on `samples/synthetic_start` (`python main.py <bundle>`). Not yet tried on a clean machine.
- **Clean-machine test** on a second user account or machine before submitting, following only the README.
- **Hygiene:** no machine files tracked (`imu_addresses.json` already ignored), `.gitattributes` for line endings (currently CRLF warnings), fix the mojibake in the README, remove the `<repo-url>` placeholder, check the repo for material we may not publish.

## 9. Data acquisition plan (we have only desk tests, so plan recordings properly)
`[PARTIAL]` 9 self-made recordings were audited in `data/` (desk tests, old protocol, not S1 to S4); `s2_1` follows the new protocol. **Synthetic sample bundle `[DONE]`** (`samples/synthetic_start`, built by `tools/make_sample.py`, 0.3 MB, known ground truth offset -0.40 s, `tests/test_sample.py`). **No real repo sample yet:** the real takes (e.g. `s2_1`) show identifiable people incl. a bystander, so they stay out of git unless faces are removed or everyone agrees.

Record deliberately, with the new protocol, and name takes so the regression tests can find them. All with the fixed tripod camera, sensor on the sled/athlete, marker mounted rigidly next to it.

| Set | What | Why |
|---|---|---|
| S1 sync takes (5) | hold still, slow pull-back to a clear extreme, push, hold (optional shake first) | ground truth for the sync accuracy target; the sample for the repo |
| S2 start-like takes (5+) | hold still, then a luge-start-like pull-back and push on a sled/chair/cart, marker in view throughout | realistic M1 to M3 evidence |
| S3 hard cases (3) | marker partly hidden, low light, fast motion, different camera index | tracker limits, written into `decisions.md` |
| S4 ramp visit, 10 Dec | if allowed, record on the real ramp with sensor and camera | the only real luge data; ask permission first |

Per take notes: who, camera position, marker size and distance, lighting, what happened. The repo sample is one S1/S2 take, shortened (about 8 s, 640x480 or smaller, no identifiable face), a few MB, committed with a `.gitignore` exception. Add a synthetic bundle too so the tests do not depend on real data.

## 10. Phases, acceptance criteria and order
Dates are a proposal: the Sakai deadline is `[CONFIRM]`. Assume an **internal feature freeze on Wed 9 Dec**, video recorded 10 to 12 Dec, with slack for a deadline that may land earlier or later. Rule from the team agreement: a Must that is unreliable blocks every optional.

| Phase | Work | Done when (evidence required) |
|---|---|---|
| **0. Foundations** (27 to 28 Nov) `[PARTIAL]`: process, plan, submission checklist and tracker docs written; deps pinned and split, `.gitattributes`, package restructure done; lecturer questions answered by the team (section 11); CI workflow written (`.github/workflows/tests.yml`, not yet run on GitHub); S1 recordings and sample data still open | Commit the working tree; send the lecturer questions (section 11); restructure package per section 4 without changing behaviour; pin deps; CI; sample-data policy; S1 recordings made | tests still green after restructure; S1 data on the Drive; questions sent |
| **1. Reliable base** (28 Nov to 2 Dec) `[TODO]` | New tracker (ROI search, quality flags, speed); IMU processing (gravity removal, pitch, units); sync from max extension (primary) + onset/settle + cross-correlation check + quality + manual override; bundle read/write | S1/S2 takes: sync within one frame of the max-extension landmark on at least 4 of 5; tracker under real-time and at least 95 % found where the marker is fully visible *(proposed)*; GUI shows the quality badge; M1 to M3 evidence logged in the tracker |
| **2. Analysis tab** `[PARTIAL]` (2 to 5 Dec; built 26 Nov: player, cursor, plots, kinematics, metres from marker size, acceleration check, markers, save/load; compare view done; open: try everything on a real S1 take) | Video panel, player, shared cursor, plots on common timeline, kinematics (speed, acceleration, metres), acceleration overlay validation, annotations, save/load | O1, O3, O4, O5 shown on the sample bundle; save, restart, load gives an identical view |
| **3. Hardening + recording flow** `[TODO]` (5 to 8 Dec) | Countdown (HOLD STILL, GO, optional shake) and an on-screen reminder to pull back and push in the Measurement tab; S2/S3 recordings; failure-case tests; `/review-drill` | a fresh S2 take records, tracks, syncs and loads end to end; failure messages checked |
| **4. Optionals** `[TODO]` (8 to 9 Dec) | Pose (O6) if the library is allowed and time remains; O7 comparison view if agreed | each shown on the sample bundle |
| **5. Submission package** `[TODO]` (9 to 12 Dec) | Grader README and Quick Start, launchers, clean-machine test, docs and AI-use log final, record and edit the video, submit | every item in `docs/submission-checklist.md` ticked |

| **6. Ramp day, 10 Dec (end step, only if allowed)** | Build for our setup first; the ramp is a bonus, not a dependency. If the visit is confirmed: bring the full kit (tripod, marker, sensor, charged laptop, spare storage), run the clean-machine-tested app, do the camera and marker check on site, record several real starts with the protocol, export, track and sync them on the spot. | S4 takes saved as bundles; at least one real start tracked and synced, or a written note of why not. Only if good, add a short segment to the video; otherwise the video stands on S1 to S3 |

If time runs out, cut in this order: O6, O7, compare view, metres calibration. Never cut Phase 1 or the Quick Start.

## 11. Questions for the lecturers, and our decisions (26 Nov)
We did not wait for answers where the team could decide. Still to ask or confirm are marked `[CONFIRM]`.
1. Meaning of "alpha_x-z, omega_x-z" and how M1/M2 are judged. `[CONFIRM]` (working reading in 5.1).
2. Optional weights: **capped at 100 %** (team knowledge). Going beyond is allowed but unrewarded, so we aim for a safe 100 % (see section 1). Save button 8 % or 6 % remains `[CONFIRM]`, it does not change the plan.
3. Submission: **we build for our setup** (Windows, Python 3.10, our sensor) and ship sample data so it also runs without the sensor. Sakai deadline and whether a repo link is enough remain `[CONFIRM]`.
4. Ramp recording on 10 Dec: **not sure**. We build for our own setup now and keep a final step for that day (phase 6). Ask for permission and for access to real luge data.
5. Sync method: **settled by the team**: it is derived from the maximum-extension point of the start (athlete pushed furthest back, velocity zero), not from some other technique (section 5.3). The extra shake and cross-correlation are only supporting checks. Whether a ready-made pose library (MediaPipe) is allowed for O6 is still `[CONFIRM]`; O6 is last in the cut list anyway.
6. AI use: **allowed as long as we use it properly and understand the concepts**. No special documentation was asked for. We keep the AI-use log and the `/explain`, `/quiz` understanding routine so each of us can explain every module (principle 8).

## 12. Video storyboard (plan the app around it)
About 8 to 10 minutes. 1) Problem and setup photo (30 s). 2) Quick Start, one install and one launch, on the sample (45 s). 3) Measurement tab: camera and marker check, IMU connect, shake/hold/go, record, export, auto-track (2 min, or a clip of a prior recording if live is risky). 4) Sync: the quality badge, the max-extension landmarks aligned, the acceleration overlay validating it, a manual override (2 min). 5) Analysis tab: player with cursor, markers, save and reload, compare, pose (3 min). 6) Limits and what we would do next, honestly (30 s). Record the screen in OBS; keep the live recording segment separate so a failed take never ruins the rest.

## 13. Risks
| Risk | Effect | Mitigation |
|---|---|---|
| Sync still unreliable on real data | M3 (9 %) and trust in everything else | recordings that contain a clear max-extension movement, robust detector, quality badge, manual override, acceleration overlay as validation |
| No real luge data | judged on desk-scale tests | state it in the video; ask for ramp recording on 10 Dec; S2 start-like takes |
| Tracking fails under motion blur or low light | M2 (30 %) | ROI search, exposure setting, bigger marker, document limits from S3 |
| Grader cannot install | everything | pinned deps, launchers, sample bundle, clean-machine test, offline path without SDK |
| Time (two people, Dec) | optionals dropped | strict phase order, cut list above, one small step per change |
| Team does not understand AI-written code | grading and honesty | `/explain` and `/quiz` after each module, understanding log only ticked by the person |
| Repo contains material we may not publish | policy | check course material and athlete photo before sharing the link |

## 14. Ownership (to fill in)
Lukas: `[ ]` Samuel: `[ ]`. Suggested split to keep both people on everything: one owns vision + sync, the other IMU + bundle + analysis GUI, and each reviews and quizzes the other's modules. Record the split in `docs/requirements-tracker.md`.
