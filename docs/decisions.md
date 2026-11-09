# Decisions and open design questions

The lecturers' slides 21-25 (deck 03) list what the team must agree on ("let's find a common ground"). Below: each question, a **recommended default** (our proposal, not a lecturer statement) and what needs confirming. Replace `proposed` with `decided` plus date and reason when settled. Findings from real data go in the last section.

| # | Topic | Questions from the slides | Proposed default | Status |
|---|---|---|---|---|
| D1 | Geometry | Where is the athlete, the camera? Orientation of both? Boundary conditions for markers? | Camera fixed on a tripod, side view, looking perpendicular to the sled's direction of motion (as in `reference/luge-start.jpg`). Marker on the sled, facing the camera, rigid with the sled. | proposed `[CONFIRM]` |
| D2 | IMU | Where is it placed, which orientation, expected accelerations and angular rates? | On the sled (the photo seems to show a small blue light on the sled, `[CONFIRM]` that it is the IMU). Write the axis definition into this file with a sketch. Expected ranges: read from the real recording, do not guess. | open |
| D3 | Camera | Which camera, compatible with the video package, minimum frame rate and resolution? | Laptop camera (README). Highest fps the camera really delivers, fixed exposure if possible to reduce blur. Measure the real fps and the smallest marker size in pixels that is still detected, then fix the minimums. | open |
| D4 | Marker | Colour or ArUco? | ArUco first (ID-coded, robust to light, starter notebook 01); coloured marker as fallback if ArUco fails at speed (notebook 00). | proposed |
| D5 | Video processing | OpenCV or YOLO? Storage of positions? What if a task fails? | OpenCV. Positions stored per frame as `t_s, x_px, y_px` (NaN when lost) in one CSV per run, same format later used by the Save button. A failed stage shows a message and stops that stage only. | proposed |
| D6 | Visualisation | Tkinter, Dash? Live or not? First step? Logical order? | Tkinter (preferred by the course) with matplotlib embedded. Offline first (load video and IMU file, process, show). Live is a stretch goal, decide after M1-M4 work. Order: see `mvp-plan.md`. | proposed |
| D7 | Sync method | (implicit in the task) | Align one event in both signals, pure time shift (lecturers' demo). Cross-correlation of two different quantities (position vs acceleration) is not directly meaningful without differentiating one of them; keep it as a second option only if the event method proves unreliable. | proposed |
| D8 | Time base | | Video time from frame index and measured fps; IMU time from its own timestamp, both as seconds since their first sample. Offset applied to the IMU only. | proposed |
| D9 | Units | | Pixels for position (calibrating to metres needs a known length in the scene; do it only if time allows or if the lecturers ask). | proposed |

## Findings from real data (fill in, with the file and date)
- Xsens DOT export: columns, time unit, sampling rate, units: `[to read from a real file]`
- Video: real fps, resolution, codec, marker size in pixels at start and end: `[to measure]`
- Which IMU channel shows the sync event most clearly, and why: `[to find]`
- Detection failure cases seen (blur, glare, marker hidden by the athlete): `[to log]`
