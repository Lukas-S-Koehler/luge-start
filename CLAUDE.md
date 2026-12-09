# Luge Start: project context for Claude

You are helping a small MCI student team (Lukas koehler, Samuel Marxer) build the semester project of **Device Development in Top-Class Sports** (WS2026, code MGST-B-5-GES-GES-ILV, lecturers Bernhard Hollaus and Martin Nocker). Read this file fully at the start of every session. Then read `docs/requirements-tracker.md` (what is done) and the doc the task touches. Do not load every doc.

## The one thing that is graded
100 % of the course grade is the assessment of the requirements by the two lecturers (Bernhard Hollaus, Martin Nocker), who are also the client. **Format changed on 26 Nov 2026:** no live presentation (the class visits the Rodel Austria ramp on 10 Dec). Instead the team submits via Sakai (due 10.12.2026 23:59, resubmission until 20.12.2026):
1. a **screen-recorded video** of the GUI showing what the app does, how the GUI works, and how video and IMU data are analysed (extra material welcome),
2. the **complete source code** (Git repo link),
3. a short **Quick Start** (install, configure, run), ideally with **example video and IMU data**.

They will run our program from our instructions. So:
- **Functionality is what counts, and it must be visible in the video.** A feature the GUI does not show does not exist for the graders. A plain system that works end to end beats a clever, half-working one.
- **The offline path must run on a stranger's machine**: open the bundled example recording, synchronise, analyse, with no Xsens sensor, no SDK, no Drive. Live recording (Windows, Python 3.10, Xsens SDK) is a bonus we show in the video.
- **Every team member must understand every part** (team decision, kept). AI use is allowed, but each person must be able to say what each part does and why.
- Reproducibility over live robustness: pinned versions, no machine-specific files, no placeholders in the README.

## What the system must do
Synchronise two data streams of a luge start and show them together in a GUI.
1. Video (laptop camera): track a marker, giving luge position `x(t)`, `y(t)` per frame.
2. IMU (Xsens DOT): acceleration and angular rate of the starting movement.
3. Find the same physical event in both signals (video: "maximum extension" / latest local minimum of `x` before the final push; IMU: the matching turning point) and **shift the time axis** so they line up.
4. Show the synchronised signals in a Tkinter GUI (measurement tab).

Requirements (weights as given by the lecturers; source `03_Source/.../mci-luge-start/README.md`, slides 03 and 04):

| ID | Requirement | Weight | MoSCoW |
|---|---|---|---|
| M1 | IMU: measure the starting movement, alpha and omega in x-z (wording from the README, meaning `[CONFIRM]`) | 30 % | Must |
| M2 | Camera and marker: measure the starting movement, x and y | 30 % | Must |
| M3 | Synchronise the two measurements | 9 % | Must |
| M4 | GUI with a measurement tab showing the synchronised signals | 9 % | Must |
| O1 | Embed a synchronised video in the measurement tab | 8 % | Optional |
| O2 | Save button: save video and signals in a unique form | 8 % (README) or 6 % (slide 16) `[CONFIRM]` | Optional |
| O3 | Set markers in the signals (e.g. "1st push on the ice"); saved with video and signals | 6 % | Optional |
| O4 | Analysis tab: save, load and visualise measurements | 8 % | Optional |
| O5 | Video player: jump to a frame, vertical line in the signals shows where you are | 8 % | Optional |
| O6 | Pose estimation in the analysis tab | 8 % | Optional |
| O7 | Own ideas: **talk to the lecturers first** | `[CONFIRM]` | Optional |

Must-haves are 78 %. How the optionals add up (they exceed 100 %) and whether the total is capped is `[CONFIRM]` with the lecturers. Boundary conditions: 2-3 people per team, reference all third-party code.

## Working rules (the team's agreement)
1. **MVP before everything.** Order: (a) get IMU data into Python and plot it, (b) get video data in and track the marker, (c) a window that plots something, (d) combine into one standalone program, (e) sync, (f) optionals one at a time, cheapest first. Do not start an optional while a Must is unreliable.
2. **Smallest thing that works.** Plain Python: numpy, OpenCV, scipy, matplotlib, tkinter, pandas. Ask before adding a dependency and say why.
3. **One small step per change.** Write it, run it on real or synthetic data, show the result, then move on. Never rewrite several modules in one go.
4. **Explain as you build (the understanding rule).** After writing or changing a non-trivial piece, give: what it does in plain words, the data in and out with units, why this approach, what breaks it. Then ask **three oral-style questions** and let the person answer. This is the team's own study routine and is not tracked in the repo. Never claim on anyone's behalf that they understood something. `/explain` and `/quiz` automate this.
5. **Readable code.** Short functions, domain names, units in names (`t_s`, `x_px`, `acc_ms2`), comments say *why*. No cleverness a team member cannot explain.
6. **Reference third-party code** in the file and in `docs/references.md` (course requirement). Notebooks in `notebooks/` come from the course starter repo.
7. **Log AI use** in `docs/ai-use-log.md` (what, which files, who understood it). MCI's AI regulations (Academic Walkthrough) apply and non-compliance is graded negatively; the exact rules for this course are `[CONFIRM]`. Never present AI output as understood when it is not.
8. **No invented facts.** Do not guess the Xsens CSV columns, sampling rates, camera frame rate or thresholds. Read the real file, print it, and write what you saw into `docs/decisions.md`. Mark assumptions `[CONFIRM]`.
9. **Fail visibly.** Marker lost, IMU file in the wrong format, no sync event found: the GUI shows a clear message and keeps running.
10. **Data stays out of git.** Videos and IMU recordings live in the team's Google Drive and are copied into `data/` (git-ignored). Only tiny synthetic samples may be committed. The repo is public from 10.12.2026; recordings showing people stay in the Drive, the athlete photo and the Xsens manual were removed.

## Technical background (from the lecturers' slides, so we know what to expect)
- **IMU integration drifts.** Integrating acceleration twice to get position grows without bound. Use the IMU for events, accelerations and angular rates, not for position.
- **Camera tracking is noisy.** Raw `x(t)` needs filtering before extremes are detected.
- Synchronisation is a **pure time shift**: shapes stay, only the timeline moves. The lecturers' concept demo is `reference/luge-start-sync-demo.html` (synthetic data, event = latest local minimum of `x` before the final push, aligned with the velocity turning point).
- Starter notebooks in `notebooks/`: `00` coloured-marker tracking (HSV threshold, contours), `01` ArUco (more robust, ID-coded, `DICT_6X6_250`, marker 42), `02` Tkinter step by step (labels, buttons, matplotlib embed, tabs, markers, save).
- Video timing pitfall: a webcam's reported fps is often wrong. Compute time per frame carefully and check against the real video length (`docs/decisions.md`).
- IMU timing pitfall: the IMU has its own clock and starts at an unknown time relative to the video. That unknown offset is exactly what M3 solves.

## Structure
```
main.py                 entry point (python main.py [bundle name])
lugestart/
  models.py             data contracts: MarkerTrack, ImuRecording, Event, SyncResult
  io/imu_csv.py         IMU file -> ImuRecording
  io/bundle.py          save/load a take (video, signals, sync, annotations) (O2-O4)
  vision/tracker.py     video -> MarkerTrack (ArUco 42)
  imu/processing.py     gyro bias, pitch (complementary filter), sled-frame rotation
  sync/xcorr.py         main sync: acceleration cross-correlation, max-extension landmark
  sync/events.py, sync/estimate.py  fallback event-based sync
  analysis/             summary.py (start summary), kinematics.py, compare.py
  record/webcam.py      camera check and recording (Windows)
  record/imu_recorder.py  Xsens DOT over Bluetooth, onboard 120 Hz recording and export
  gui/                  app.py (tabs), video_panel.py (O1/O5), analysis.py (O4), compare.py, plotting.py
tools/results_report.py all-takes figures for docs/results/
tests/                  pytest suite
data/                   local recordings (git-ignored)
docs/                   requirements tracker, architecture, decisions, results, AI-use log; archive/ holds old planning notes
```

## Where things are
- Requirements and evidence: `docs/requirements-tracker.md`
- Architecture and data contracts: `docs/architecture.md`
- Design decisions and real-data findings: `docs/decisions.md`
- Results figures over all takes: `docs/results/` (regenerate with `tools/results_report.py`)
- Old plans, course extract, set-up notes: `docs/archive/`

## Status (update at the end of each session)
- 2026-11-09: repo scaffolded from the course starter plus slide analysis. No code implemented. Team, repo URL, recordings from the 30 Oct data acquisition still open at that point.
- 2026-11-11: IMU loader (both CSV layouts), SDK recorder over Bluetooth (blau, 120 Hz), webcam recording, ArUco tracking, events, sync and a Tkinter window with record/load/sync are written and tested on synthetic data plus real IMU files. Not yet tested: marker on a real recording, sync on a real start. Quizzes pending; nobody has ticked understood. SDK needs the Python 3.10 venv (numpy<2).

- 2026-11-26: assessment changed to video + code + Quick Start (see above). Audit on 9 real recordings in `data/` (all self-made tests, no real luge data): marker found in 9-85 % of frames, max-extension sync found no event in any, still-phase sync gives inconsistent offsets (seconds apart between onset and settle), 4 of 9 find nothing, tracking is slow (about 1 min per 15 s video). Sync and tracking are therefore **not** submission-ready; M1-M4 are `wip`, not done. Not yet built: video player / embedded video (O1, O5), save (O2), markers (O3), analysis tab (O4), pose (O6), sample data, grader Quick Start. Team goal now: fully flesh out the system (analysis visuals and optionals, Quick Start with sample data, docs cleanup), keep the understanding routine.
- 2026-12-09: real-data sync rebuilt as acceleration cross-correlation: all 10 official takes GOOD (r 0.947-0.998). Sled-frame rotation saved per take, pitch filter fixed (tau 20 s, gyro bias), max-extension landmark, O1 video panel, start summary in the Analysis tab, results report. M1-M4 and O1-O5 done; O6 (pose) not built. Submission due 10.12.2026 23:59 (resubmit until 20.12). Repo goes public.
- 2026-12-10: video recorded, PR #1 (submission) merged into main. Final cleanup before going public: plot terminology (Δθ pitch, z up, metres, hatched bands, black cursor) in all docs, placeholders resolved, decisions table rewritten as final decisions. Submission: video + code zip + `official_15` example zip + repo link.
