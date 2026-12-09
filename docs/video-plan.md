# Submission video: plan and script (draft 2026-12-09)

Due on Sakai **Thu 10.12.2026, 23:59** (resubmissions until 20.12.2026, 23:59). Length is not given `[CONFIRM]`; aim for **6-8 minutes**. Graders use it to see what the app does, how the GUI works and which features exist: **every requirement we claim must be visible and named on screen.**

## Set-up (OBS on macOS)
- Run the app from the `submission` branch: `git checkout submission`, then `./run.sh` (or `.venv/bin/python main.py`).
- OBS: one *Display Capture* (or *Window Capture* of the app) + microphone. Canvas 1920x1080, 30 fps, MP4. macOS asks for Screen Recording and Microphone permission the first time.
- Make the app window full screen and use a large font in the terminal. Close notifications (Focus mode).
- Record each section as its own clip; re-take a clip rather than the whole video. Join them in iMovie or QuickTime (or OBS scene switching).
- Open and track the takes once *before* recording, so no clip waits on tracking (tracking runs at roughly real time).
- Takes to use: **official_15** (longest clean rocking phase, 9.8 s) as the main example, **official_22** for Compare.

## Script
| # | Clip | Shows | Requirement | Say (short) |
|---|---|---|---|---|
| 1 | Intro (30 s) | Title slide or the start video playing; team names | - | Task: coaches need the video and IMU of a luge start on one time axis. Set-up: sled with ArUco marker and Xsens DOT, laptop camera from the side. |
| 2 | Quick Start (30 s) | Terminal: `git clone`, `./run.sh`; app opens on `samples/synthetic_start` | Quick Start | One command installs and opens the example. |
| 3 | Open a real take (45 s) | Measurement tab, *Open recording...* -> official_15; info line (video 15 s, 30 fps, marker found %) | M2 | Marker tracked frame by frame (ArUco, OpenCV); x and y in pixels. |
| 4 | IMU signals (45 s) | Acceleration x-z without gravity, alpha (pitch) and omega | M1 | Alpha from a complementary filter (gyro short term, accelerometer long term), omega is the pitch rate. |
| 5 | Synchronise (90 s) | Press *Synchronise*: status line (offset about -0.08 s, GOOD, sensor -y = forward), sync line in all plots | M3, M4 | Why: IMU and camera have separate clocks. How: the sled acceleration from the video (marker x differentiated twice) and from the IMU have the same shape; we low-pass both at 2 Hz and take the time shift with the best correlation. Pure time shift, the shapes are untouched. Evidence: all 10 official takes GOOD, r 0.95-1.00. Fallbacks: event method and *Manual sync* (show it in 10 s). |
| 6 | Analysis tab (90 s) | Video player synced with the plots; slider, play, step; vertical line moves in every plot; click a plot to jump | O1, O5 | |
| 7 | Markers (45 s) | Auto landmarks (movement start, sync landmark, peak speed); add "1st push", rename, delete | O3 | |
| 8 | Save / load / compare (60 s) | *Save bundle* (one folder: video, IMU, tracking, sync, marks), reopen it; *Compare...* official_15 vs official_22 aligned on the sync landmark | O2, O4 | |
| 9 | Limits and next steps (45 s) | The tracking gap in the push (marker plot) | honest limits | Marker lost by motion blur in the fast push: shorter exposure / higher fps camera, or fill the gap with the synced IMU. Pose estimation (O6) not done. |
| 10 | Optional: recording (30 s) | Only from a Windows laptop with the Xsens SDK: *Record a new take* panel | bonus | Recording needs Windows + the Movella SDK; analysis runs anywhere. |
| 11 | Outro (10 s) | Repo link, README | | |

## After recording
- Watch it once end to end at full screen: readable text, audible voice, every requirement named.
- Sakai upload: the video, the repo link, and a zip of the `submission` branch (`git archive -o luge-start.zip submission`). Optional: one real take (e.g. official_15 as a saved bundle) in the zip as example data, if everyone visible in it agrees.
- Repo access: the repo is private; add the lecturers as collaborators (GitHub usernames `[CONFIRM]`) or tell them it is in the zip.
