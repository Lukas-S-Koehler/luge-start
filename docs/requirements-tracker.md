# Requirements tracker

Single place for "where are we". Update at the end of every work session. Weights are the lecturers' (README and slides 03/04). A requirement counts as **done** only with evidence from a real recording, not from synthetic data alone.

Status: `todo` / `wip` / `works on sample` / `works on fresh recording` (FAT-ready).
**Understood by** = people who ticked it in `understanding-log.md` after answering the three questions.

| ID | Requirement | Weight | Owner | Status | Module | Evidence (file, date) | Understood by |
|---|---|---|---|---|---|---|---|
| M1 | IMU: starting movement alpha and omega in x-z (`[CONFIRM]` meaning) | 30 % | | works on sample | `io/imu_csv.py`, `record/imu_recorder.py` | `tests/test_imu.py`; real recording via SDK, 120 Hz, 2026-11-11 (`data/test_recorder.csv`); not yet from a luge start | |
| M2 | Camera and marker: starting movement x, y | 30 % | | wip | `vision/tracker.py` | synthetic video `tests/test_video_tracking.py`; real, 2026-11-26 audit: marker found in 9-85 % of frames across 9 recordings, tracking about 1 min per 15 s video. **`data/s2_1` (26 Nov, new protocol): found 93 %, 18 s for a 15 s clip (faster than real time)**; only gap is the final push (second 7), marker then at the right image edge | |
| M3 | Synchronise the two measurements | 9 % | | works on fresh recording (1 take), needs 4 of 5 | `sync/events.py`, `sync/estimate.py` | synthetic: `tests/test_sync.py`. Real, 2026-11-26 audit of 9 self-made recordings: max-extension finds no event in any; still-phase offsets inconsistent (onset vs settle differ by seconds), 4 of 9 find nothing. **`data/s2_1` (26 Nov): max-extension found, video 6.56 s, IMU 6.75 s, offset -0.19 s, correlation -0.21 s, agree within 21 ms = GOOD (under 1 frame at 30 fps).** Onset and settle fallbacks doubtful (differ by about 0.8 s). One take so far; plan asks 4 of 5 | |
| M4 | GUI, measurement tab with synchronised signals | 9 % | | wip | `gui.py` | window loads IMU/video, records both, synchronises, plots; checked with synthetic data 2026-11-11 | |
| O1 | Synchronised video in the measurement tab | 8 % | | partial | `gui/analysis.py`, `vision/video.py` | player with cursor in the Analysis tab; smoke-tested on a synthetic bundle | |
| O2 | Save button: video and signals in a unique form | 8 % or 6 % `[CONFIRM]` | | works on sample | `io/bundle.py`, `gui/app.py` | Save bundle writes one folder (video, IMU, tracking, sync, marks); saved and reopened in the GUI 2026-12-02 | |
| O3 | Markers in the signals, saved with video and signals | 6 % | | done | `gui/analysis.py`, `io/bundle.py` | add/rename/delete at cursor, saved in annotations.json; smoke-tested | |
| O4 | Analysis tab: save, load, visualise measurements | 8 % | | partial | `gui/analysis.py`, `io/bundle.py` | plots, open/save bundle, compare window (two bundles, aligned on sync landmark) | |
| O5 | Video player: jump to frame, vertical line in signals | 8 % | | done | `gui/analysis.py` | slider, play, step, click a plot; smoke-tested | |
| O6 | Pose estimation in the analysis tab | 8 % | | todo | new `pose.py` | | |
| O7 | Own idea (agree with the lecturers first) | `[CONFIRM]` | | none | | | |

Must-haves total 78 %. Optionals add 46 % (README weights) so the total exceeds 100 %; whether it is capped is `[CONFIRM]`.

## Open questions for the lecturers (they are the client)
Ask in one go, in class or by email; file the answers here with date.
1. What does "alpha_x-z, omega_x-z" mean exactly (acceleration or angle, rates, which axes), and how is the 30 % for each measurement judged: accuracy, plausibility of the curves, robustness?
2. Are the optional weights capped at 100 % in total? Save button: 8 % (README) or 6 % (slide 16)?
3. Submission (video + code + Quick Start, announced 26 Nov): deadline in Sakai? Is the repo link enough, or also a zip? Which Python/OS will they run on? Will they provide their own video/IMU data besides ours?
4. Is an Xsens DOT and real luge-start data available to us before the deadline, or do we only demo self-made tests?
5. What AI-use documentation do you expect for this course (Academic Walkthrough rules)?
6. Is pose estimation allowed with a ready-made library (e.g. MediaPipe) as long as we reference it?

