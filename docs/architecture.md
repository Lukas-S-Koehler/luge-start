# Architecture

## Data flow
```
<name>.mp4 + .times.csv ──► vision.tracker.track_marker() ──► MarkerTrack (t_s, x_px, y_px, found)
<name>_imu.csv ──────────► io.imu_csv.load_imu() ─────────► ImuRecording (t_s, acc, gyr; sensor frame)

MarkerTrack + ImuRecording ──► sync.xcorr.xcorr_sync()
        video: d²x/dt² (2 Hz low-pass)  vs  IMU: acceleration per axis (2 Hz low-pass)
        best correlation over all shifts ──► SyncResult (offset_s, quality, IMU forward axis,
                                                         landmark = max extension)
        fallbacks: sync.events (max-extension event in both signals), manual sync

ImuRecording ──► imu.processing.to_sled_frame()   (x along the sled, z up)
             ──► sync.estimate.shift_imu()         (t_video = t_imu + offset_s; values unchanged)
             ──► imu.processing.pitch_deg(), linear_acc_xz()   pitch Δθ, pitch rate ω_y, a_x/a_z (M1)

GUI (gui/app.py)
  Measurement tab: phase strip, marker x/z in metres, a_x/a_z, Δθ, ω_y on the video clock (M4), video panel (O1, gui/video_panel.py)
  Analysis tab (gui/analysis.py): video player (O5), kinematics (analysis/kinematics.py), markers (O3, sync/marks.py),
                                  start summary (analysis/summary.py), compare (analysis/compare.py), bundles (O2, O4, io/bundle.py)
```

## Components
| Module | Job | Requirement |
|---|---|---|
| `io/imu_csv.py` | Read both Xsens export layouts (phone app, SDK) | M1 |
| `vision/tracker.py` | ArUco marker per frame; ROI search after a hit, full search after a loss; frame times from the `.times.csv` | M2 |
| `sync/xcorr.py` | Acceleration correlation, IMU forward axis, max-extension landmark | M3 |
| `sync/events.py`, `sync/estimate.py` | Event method, manual sync, shift | M3 |
| `imu/processing.py` | Sled frame, pitch (complementary filter), gravity removal, zero-phase low-pass | M1 |
| `sync/marks.py` | Automatic landmarks | O3 |
| `analysis/kinematics.py` | Marker in the sled frame (x = direction of travel, z = up), smoothed position, velocity, acceleration; optional metres | M2, O4 |
| `analysis/summary.py` | Start summary: rocking phase, pull-back, push from the IMU | O4 |
| `analysis/compare.py` | Two starts aligned on max extension | O4 |
| `io/bundle.py` | Save / open one folder per recording | O2, O4 |
| `gui/*` | Tkinter app; only `gui/` imports Tkinter | M4, O1, O3-O5 |
| `record/*` | Webcam and Xsens DOT recording (Windows, SDK) | recording |
| `tools/results_report.py` | Result figures over many takes | evidence |

## Rules that keep it simple
- Data contracts in `models.py`; raw data is never modified (shifts and rotations make copies).
- Units in names (`t_s`, `x_px`); every function says what it does and why in its docstring.
- Failures are shown in the GUI status line; the app keeps running.
