# Requirements tracker

Single place for "where are we". Update at the end of every work session. Weights are the lecturers' (README and slides 03/04). A requirement counts as **done** only with evidence from a real recording, not from synthetic data alone.

Status: `todo` / `wip` / `works on sample` / `works on fresh recording` (FAT-ready).
**Understood by** = people who ticked it in `understanding-log.md` after answering the three questions.

| ID | Requirement | Weight | Owner | Status | Module | Evidence (file, date) | Understood by |
|---|---|---|---|---|---|---|---|
| M1 | IMU: starting movement alpha and omega in x-z (`[CONFIRM]` meaning) | 30 % | | works on sample | `imu.py`, `imu_recorder.py` | `tests/test_imu.py`; real recording via SDK, 120 Hz, 2026-11-11 (`data/test_recorder.csv`); not yet from a luge start | |
| M2 | Camera and marker: starting movement x, y | 30 % | | wip | `video_tracking.py` | synthetic video `tests/test_video_tracking.py`; laptop webcam records (640x480, 30 fps) 2026-11-11; marker not yet tracked on a real recording | |
| M3 | Synchronise the two measurements | 9 % | | wip | `events.py`, `sync.py` | synthetic only (`tests/test_sync.py`, offset error 0.02 s); IMU event definition `[CONFIRM]` on real data | |
| M4 | GUI, measurement tab with synchronised signals | 9 % | | wip | `gui.py` | window loads IMU/video, records both, synchronises, plots; checked with synthetic data 2026-11-11 | |
| O1 | Synchronised video in the measurement tab | 8 % | | wip | `gui.py` | window loads IMU/video, records both, synchronises, plots; checked with synthetic data 2026-11-11 | |
| O2 | Save button: video and signals in a unique form | 8 % or 6 % `[CONFIRM]` | | todo | new `storage.py` | | |
| O3 | Markers in the signals, saved with video and signals | 6 % | | todo | `gui.py`, `storage.py` | | |
| O4 | Analysis tab: save, load, visualise measurements | 8 % | | todo | `gui.py`, `storage.py` | | |
| O5 | Video player: jump to frame, vertical line in signals | 8 % | | wip | `gui.py` | window loads IMU/video, records both, synchronises, plots; checked with synthetic data 2026-11-11 | |
| O6 | Pose estimation in the analysis tab | 8 % | | todo | new `pose.py` | | |
| O7 | Own idea (agree with the lecturers first) | `[CONFIRM]` | | none | | | |

Must-haves total 78 %. Optionals add 46 % (README weights) so the total exceeds 100 %; whether it is capped is `[CONFIRM]`.

## Open questions for the lecturers (they are the client)
Ask in one go, in class or by email; file the answers here with date.
1. What does "alpha_x-z, omega_x-z" mean exactly (acceleration or angle, rates, which axes), and how is the 30 % for each measurement judged: accuracy, plausibility of the curves, robustness?
2. Are the optional weights capped at 100 % in total? Save button: 8 % (README) or 6 % (slide 16)?
3. At the FAT: live measurement with a new run, or recorded files we bring? Do you bring your own video or IMU data?
4. Which hardware will be used at the FAT (our laptop and camera, or yours)? Is an Xsens DOT available to us until then?
5. What AI-use documentation do you expect for this course (Academic Walkthrough rules)?
6. Is pose estimation allowed with a ready-made library (e.g. MediaPipe) as long as we reference it?

