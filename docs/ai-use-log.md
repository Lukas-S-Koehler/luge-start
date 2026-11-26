# AI use log

MCI regulates AI use (Academic Walkthrough). Non-compliance leads to a negative grade and further measures. The course overview says so, but not the detailed rules for this course, so: `[CONFIRM]` with the lecturers what has to be documented, and read the Academic Walkthrough section on AI.

Until we know better, we log honestly every time AI wrote or changed project code, text or analysis.

| Date | Person | Tool | What for | Files | Checked / understood by |
|---|---|---|---|---|---|
| 2026-11-09 | Lukas | Claude | Project scaffold: structure, docs, code stubs, slash commands | whole repo | (to review) |
| 2026-11-11 | Lukas | Claude | IMU loader, SDK recorder (Bluetooth), webcam recording, ArUco tracking, event detection, sync, Tkinter window, tests | `lugestart/imu.py`, `imu_recorder.py`, `video_tracking.py`, `events.py`, `sync.py`, `gui.py`, `tests/`, `experiments/sdk_try/` | (to review: quiz pending, nobody has ticked understood yet) |
| 2026-11-26 | Lukas | Claude | Phase 1 step 1: IMU processing (pitch by complementary filter, gravity removal, zero-phase low-pass) | `lugestart/imu/`, `tests/test_imu_processing.py` | (to review: quiz pending) |
| 2026-11-26 | Lukas | Claude | Phase 2: Analysis tab (video player, shared cursor, markers, kinematics, acceleration sync check) | `lugestart/gui/analysis.py`, `lugestart/vision/video.py`, `lugestart/analysis/kinematics.py`, `tests/test_kinematics.py` | (to review: quiz pending) |
| 2026-11-26 | Lukas | Claude | Compare view: two starts overlaid, aligned on the sync landmark | `lugestart/analysis/compare.py`, `lugestart/gui/compare.py`, `tests/test_compare.py` | (to review: quiz pending) |
