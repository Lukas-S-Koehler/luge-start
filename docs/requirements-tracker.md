# Requirements tracker

Weights are the lecturers' (course README and slides 03/04). Evidence is from the 10 official takes recorded with the official set-up (`official_1, 12-15` and `official_21-25`, 9 Dec 2026) unless noted; figures in `docs/results/` (`python tools/results_report.py data/ --out docs/results`).

| ID | Requirement | Weight | Status | Where in the code | Evidence |
|---|---|---|---|---|---|
| M1 | IMU: starting movement, alpha and omega in x-z | 30 % | done | `io/imu_csv.py`, `imu/processing.py`, `gui/app.py` | Acceleration a_x (travel) and a_z (up), gravity removed; seat pitch as change from the still start (Δθ, complementary filter, tau 20 s, gyro offset removed) and pitch rate ω_y, each in its own plot, raw faint and 3 Hz low-pass bold; gravity is the value the sensor reads at rest (10.33 m/s², so a_z is about zero); the IMU is rotated into the sled frame after the sync. `pitch_filter.png`; `tests/test_imu_processing.py`, `tests/test_imu.py` |
| M2 | Camera and marker: starting movement x, y | 30 % | done | `vision/tracker.py`, `analysis/kinematics.py` | ArUco marker 42 tracked frame by frame (ROI search, re-detection after a loss); found in 35-73 % of frames: all of the rocking phase, lost in the blurred push and after the sled has left (`tracking_coverage.png`). Position in metres from the 150 mm marker (about 2.7 mm/px), x = direction of travel, z = up. Lost frames are shown as hatched bands, never filled silently. `tests/test_video_tracking.py`, `tests/test_kinematics.py` |
| M3 | Synchronise the two measurements | 9 % | done | `sync/xcorr.py` (first), `sync/events.py`, `sync/estimate.py` (fallbacks) | Acceleration correlation: all 10 takes GOOD, r 0.95-1.00, offsets -26 to -128 ms (`sync_all_takes.png`, `sync_summary.png`, `correlation_curve.png`). Landmark = max extension in both signals. Fallbacks: event method, manual sync. `tests/test_xcorr.py`, `tests/test_sync.py` |
| M4 | GUI, measurement tab with synchronised signals | 9 % | done | `gui/app.py` | Phase strip (rest, rocking, push, glide) and plots on one time axis, the video clock: marker x/z (M2), IMU a_x/a_z, Δθ, ω_y (M1); sync badge with offset and r; max-extension landmark; status line |
| O1 | Synchronised video in the measurement tab | 8 % | done | `gui/video_panel.py` | Video panel next to the plots; black cursor line in every plot; click a plot to jump |
| O2 | Save button: video and signals in a unique form | 8 % / 6 % | done | `io/bundle.py` | Save bundle = one folder (video, IMU file, tracking, sync incl. IMU frame, marks, meta); reopened identically. `tests/test_bundle.py` |
| O3 | Markers in the signals, saved with the data | 6 % | done | `sync/marks.py`, `gui/analysis.py` | Automatic landmarks (movement start, max extension, peak speed) plus add / rename / delete; saved in `annotations.json` |
| O4 | Analysis tab: save, load, visualise | 8 % | done | `gui/analysis.py`, `analysis/compare.py`, `analysis/summary.py` | Open/save bundle, position, velocity and acceleration along the direction of travel (video and IMU overlaid with agreement r), pitch and pitch rate under "more plots", start summary (rocking phase, pull-back, push acceleration and speed gain from the IMU), Compare two starts aligned on max extension. `tests/test_compare.py`, `tests/test_summary.py` |
| O5 | Video player: jump to a frame, vertical line in the signals | 8 % | done | `gui/analysis.py`, `vision/video.py` | Play (speeds), step, slider, click a plot or a marker to jump; cursor line in every plot; marker ring and trail on the video |
| O6 | Pose estimation | 8 % | not done | | |
| - | Quick Start with example data | - | done | `README.md`, `run.sh`, `run.bat`, `samples/` | Synthetic example in the repo; a real take as a bundle in the submission zip |

## Our reading of open wording
- "alpha_x-z, omega_x-z" (M1): we show the acceleration in the x-z plane of the sled, the pitch angle (as change from the still start) and the pitch rate.
- Whether the optional weights are capped at 100 %.
