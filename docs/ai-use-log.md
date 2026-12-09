# AI use log

MCI allows AI tools when their use is documented (Academic Walkthrough). We used Claude (Anthropic) as a coding assistant. This log lists every session in which it wrote or changed project code, text or analysis. Every change was run, tested with the automated tests in `tests/` and checked on our own recordings before it was kept; design decisions and the evidence behind them are in `docs/decisions.md`.

| Date | Person | Tool | What for | Files |
|---|---|---|---|---|
| 2026-11-09 | Lukas | Claude | Project scaffold: structure, docs, code stubs, slash commands | whole repo |
| 2026-11-11 | Lukas | Claude | IMU loader, SDK recorder (Bluetooth), webcam recording, ArUco tracking, event detection, sync, Tkinter window, tests | `lugestart/imu.py`, `imu_recorder.py`, `video_tracking.py`, `events.py`, `sync.py`, `gui.py`, `tests/`, `experiments/sdk_try/` |
| 2026-11-26 | Lukas | Claude | Phase 1 step 1: IMU processing (pitch by complementary filter, gravity removal, zero-phase low-pass) | `lugestart/imu/`, `tests/test_imu_processing.py` |
| 2026-11-26 | Lukas | Claude | Phase 2: Analysis tab (video player, shared cursor, markers, kinematics, acceleration sync check) | `lugestart/gui/analysis.py`, `lugestart/vision/video.py`, `lugestart/analysis/kinematics.py`, `tests/test_kinematics.py` |
| 2026-11-26 | Lukas | Claude | Compare view: two starts overlaid, aligned on the sync landmark | `lugestart/analysis/compare.py`, `lugestart/gui/compare.py`, `tests/test_compare.py` |
| 2026-12-02 | Lukas | Claude | Recording audit and stability (fps written to mp4, frame-time smoothing, loud failure on camera loss), automatic landmarks (movement start, max extension, peak speed), Measurement tab cleanup (layout, button states, open/save flows, plot labels) | `lugestart/record/webcam.py`, `vision/tracker.py`, `sync/marks.py`, `gui/app.py`, `gui/analysis.py`, `tests/` |
| 2026-12-09 | Lukas | Claude | Acceleration-correlation sync (first choice in Synchronise), IMU sled-frame rotation for M1, merge of Samuel_gui, audit of the 10 official takes | `lugestart/sync/xcorr.py`, `imu/processing.py`, `io/bundle.py`, `models.py`, `gui/app.py`, `tests/test_xcorr.py`, `docs/decisions.md` |
| 2026-12-09 | Lukas | Claude | Max-extension landmark for the correlation sync, pitch filter fix (tau 5 s, gyro bias), raw + trend plots, marker-lost bands, pitch cache fix | `sync/xcorr.py`, `imu/processing.py`, `gui/plotting.py`, `gui/app.py`, `gui/analysis.py` |
| 2026-12-09 | Lukas | Claude | Synchronised video panel in the Measurement tab (O1) | `gui/video_panel.py`, `gui/app.py` |
| 2026-12-09 | Lukas | Claude | Start summary in the Analysis tab, results report over all takes, docs cleanup (tracker, architecture, video plan, archive) | `analysis/summary.py`, `gui/analysis.py`, `tools/results_report.py`, `tests/test_summary.py`, `docs/` |
| 2026-12-09 | Lukas | Claude | Fix the shaking video panel (fixed widget sizes); IMU plausibility fixes (measured gravity, gyro offset, pitch tau 20 s); alpha and omega in separate plots with captions | `gui/video_panel.py`, `imu/processing.py`, `gui/app.py`, `gui/analysis.py`, `tools/results_report.py`, `tests/test_imu_processing.py` |
| 2026-12-09 | Lukas | Claude | One coordinate system for camera and IMU (x = direction of travel, up positive), Analysis tab plots along the direction of travel with video/IMU acceleration overlay, marker-size refresh and y-limit fixes | `sync/xcorr.py`, `models.py`, `analysis/kinematics.py`, `analysis/compare.py`, `gui/app.py`, `gui/analysis.py`, `gui/video_panel.py`, `tests/` |
