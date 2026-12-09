# Overall process: from setup to a synchronised measurement

Written from the code as it is now (`gui.py`, `imu_recorder.py`, `video_tracking.py`, `events.py`, `sync.py`). Each step lists what must be true **before** it starts (preconditions), what it does, what it produces, and what the app does when a precondition is violated. Update it when the code changes.

## Overview

```
 0 Setup ─► 1 Prepare ─► 2 Check camera ─► 3 Connect + countdown ─► 4 Record
                                                                      │
 8 Review ◄─ 7 Synchronise ◄─ 6 Track marker ◄─ 5 Export IMU ◄────────┘

 Offline path: 0 ─► load IMU file (A) + load video (B) ─► 7 ─► 8
```

| # | Step | Where | Output |
|---|---|---|---|
| 0 | One-time setup | terminal | working `.venv`, `python main.py` opens |
| 1 | Prepare hardware and scene | physical | sensor on, camera and marker placed |
| 2 | Check camera + marker | GUI | confirmed framing, light, exposure |
| 3 | Connect IMU, countdown | GUI | IMU connected, athlete in position |
| 4 | Record IMU + webcam | GUI | `data/<name>/<name>.mp4`, `.mp4.times.csv`, IMU recording on the sensor |
| 5 | Export IMU over Bluetooth | GUI | `data/<name>/<name>_imu.csv` |
| 6 | Track the marker | GUI | `MarkerTrack` (x, y per frame) |
| 7 | Synchronise | GUI | `SyncResult` (offset), shifted IMU |
| 8 | Review | GUI | plots on one timeline, event line |
| A/B | Load existing IMU file / video | GUI | `ImuRecording` / `MarkerTrack` |

---

## Step 0: One-time setup

**Preconditions**
- Windows laptop with a webcam and Bluetooth (the camera code uses DirectShow, so Windows only).
- **Python 3.10** (not newer: the Movella DOT SDK wheel exists only for 3.7-3.10) with Tkinter (`python -c "import tkinter"`).
- Movella DOT PC SDK 2023.6 installed (provides the wheel).
- Repo cloned, recordings are **not** in git.

**Actions**
1. `py -3.10 -m venv .venv` then `.venv\Scripts\activate`
2. `pip install -r requirements.txt`
3. `pip install "C:\Program Files\Movella\DOT PC SDK 2023.6\SDK Files\Python\x64\movelladot_pc_sdk-2023.6.0-cp310-none-win_amd64.whl"`
4. Keep `numpy<2` (the SDK needs it).
5. `python main.py`

**Done when:** the window opens. Without the SDK the app still starts and everything except recording works; recording then reports "Movella DOT SDK is not installed in this Python".

**Fails when:** the app was started with the wrong Python (not the `.venv`), so the SDK import fails.

---

## Step 1: Prepare hardware and scene

**Preconditions**
- Xsens DOT **charged and switched on**.
- Sensor **not connected** to the Xsens DOT phone app (it accepts only one connection).
- Sensor attached to the athlete or sled, orientation known (the IMU axis used for sync defaults to x; see step 7).
- Printed **ArUco marker, DICT_6X6_250, ID 42**, with a **white margin** around the black square, mounted so it moves with the athlete.
- Camera fixed (tripod). Its field of view contains the **whole start movement**, or at least the moment the movement starts or stops.
- Camera not in use by another program (Teams, Zoom, camera app).
- Good, even light on the marker; the marker is large enough in the image.
- The IMU address is known. Default `D4:22:CD:00:45:42` (sensor "blau"); other addresses can be typed in the dropdown and are remembered in `data/imu_addresses.json` (per machine, not in git).

**Output:** a scene ready for a test view.

---

## Step 2: Check camera and marker

GUI: button **Check camera + marker**.

**Preconditions**
- Step 1 done.
- Camera index is a whole number (0 = built-in webcam, 1 = first external camera, ...).
- Exposure is a number (default -5; DirectShow: value n means 2^n seconds, so -6 is about 16 ms).
- No other recording or preview is running (buttons are disabled while busy).

**What happens:** a live OpenCV window opens at 1280x720, 60 fps requested (MJPG). The marker gets a green circle when found. Close with **q** or **Esc**.

**Check before continuing**
- "marker 42 found" while the athlete is in the start position.
- Image not too dark. If dark: more light, or untick "short exposure". Short exposure reduces motion blur but darkens the image.
- Marker fully in view, with white margin.

**Fails when:** `Cannot open camera N` (wrong index, camera in use).

---

## Step 3: Connect the IMU and run the countdown

GUI: button **Record IMU + webcam** (steps 3 to 6 run as one job).

**Preconditions**
- Step 2 satisfied: marker was found.
- **Seconds is a whole number of at least 3.** Choose the length so the athlete has time to get into position and the whole start fits. The IMU records `seconds + 2` (the margin `IMU_MARGIN_S`) so the IMU contains the event even if it started slightly late.
- Recording name is optional. Folder is `data/<name>/`; an existing name gets `_2`, `_3`, ...; empty gives `luge_<timestamp>`.
- IMU address valid and sensor within Bluetooth range of the laptop.
- Athlete can see or hear the process, or someone calls it.

**What happens**
1. The camera goes live in the GUI. In a background thread the app **scans for the IMU (up to 20 s)** and connects (two tries).
2. While connecting, the live view shows "Connecting to IMU ... get in position" and "marker OK / NOT found". Frames are **not** recorded yet.
3. When the IMU is connected, a **3-2-1 countdown** runs (not recorded yet).
4. A successful address is moved to the top of the saved list.

**Fails when**
- `IMU ... not found`: sensor off, flat, out of range, or connected to the phone app. Recording is aborted, nothing is saved.
- `Could not connect to IMU`: try again.
- Camera stops delivering images.

---

## Step 4: Record IMU and webcam together

**Preconditions**
- Step 3 completed without error (IMU connected, countdown finished).
- The athlete is **still in the start position at the beginning** (see step 7: the still phase is the preferred sync event).
- The marker stays in the camera view for the movement.

**What happens**
- The first recorded video frame triggers `recorder.start(seconds + 2)`. The sensor records **by itself onboard at 120 Hz** (a Bluetooth drop during the movement loses nothing; streaming would be limited to 60 Hz).
- The webcam writes `<name>.mp4` and, for **every frame, its real capture time** into `<name>.mp4.times.csv` (a webcam's reported fps is unreliable, so tracking uses these times).
- Live view shows a red dot and `REC t / seconds`.

**Why the clocks are not shared:** video and IMU start a few milliseconds to a second apart and run on their own clocks. They are aligned in step 7 by a shared physical event, **not** by the start trigger.

**Output:** video + times file in `data/<name>/`; IMU recording stored on the sensor.

---

## Step 5: Export the IMU recording

**Preconditions**
- Step 4 finished (video file written).
- Sensor still connected and still within Bluetooth range. Keep the sensor **close to the laptop** now.
- Sensor has reported `recording stopped` (the app waits up to `seconds + 10` s, else "The IMU did not report that the recording stopped").

**What happens:** the newest onboard recording is copied over Bluetooth into `<name>_imu.csv` (columns: timestamp, Euler, acceleration, angular velocity, status). Progress is shown as `samples of expected`. The export counts as complete when the SDK says "done", or when at least 99 % of `(seconds + 2) * 120` samples arrived and nothing new came for 1.5 s. Timeout 90 s.

**Fails when:** `IMU export timed out. Try again with the sensor closer to the laptop.` The video is already saved; the IMU recording is still on the sensor and can be exported again with the DOT app or SDK.

**Note:** the csv file exists from the start and fills while data arrives, so its presence does not mean it is complete.

---

## Step 6: Track the marker in the video

**Preconditions**
- A readable video file (recorded in step 4, or loaded in step B).
- Ideally the `.mp4.times.csv` next to it. It is used only if its line count equals the number of frames; otherwise the fps stored in the video is used (less accurate for webcams).
- The marker is large and sharp enough in the frames to be detected.

**What happens** (background thread, progress every 15 frames): per frame, ArUco detection for ID 42 with fallbacks (plain, contrast boost, 2x upscale, sharpened). Frames without a detection hold **NaN** (never 0). Result: `MarkerTrack(t_s, x_px, y_px, fps, source)`.

**Fails when:** `Cannot open video` or `Video has no frames`. A marker that is never seen is **not** an error here, but the status line says "The marker (ArUco 6x6, ID 42) was never seen" and sync will fail in step 7.

---

## Step 7: Synchronise

GUI: button **Synchronise** (runs automatically after a recording).

**Preconditions**
- **Both** an `ImuRecording` and a `MarkerTrack` are loaded. Otherwise: "Load an IMU file and a video first."
- The **same physical movement** is in both recordings.
- The marker was detected in at least 30 % of the frames (`MIN_VALID_FRACTION`; ten frames for the still method).

**What happens: two methods, tried in this order**

1. **Still-phase event (preferred).** Needs no complete start in view.
   - Try **onset** (sled/athlete starts moving), then **settle** (comes to rest).
   - Video: marker speed below 25 px/s counts as still. A gap of more than 0.3 s without the marker counts as moving.
   - IMU: median-filtered angular rate magnitude below 10 deg/s counts as still. The last IMU second is ignored (the sensor spikes when it stops).
   - A still phase must last at least 0.5 s. For **onset** it must begin within 1 s of the start of the recording.
   - Both signals must show the same edge.
2. **Max-extension event (fallback).** The latest local minimum of the smoothed marker x before the final push, and in the IMU the last upward zero crossing of the integrated acceleration before the velocity maximum. Needs the full start movement in view. Tries the user's direction choice first, then the opposite (the status line says "flipped automatically").
   - Axis for the IMU: dropdown x/y/z; checkboxes "flip IMU sign", "flip video x".

Then `offset_s = t_video_event - t_imu_event` and the IMU time axis is shifted by `offset_s` (pure time shift; the signal values are not changed). The shifted time may be negative.

**Output:** `SyncResult`, shifted `ImuRecording`, red dashed event line in all plots.

**Fails when:** `No sync event found (tried both directions)`. Typical causes: the athlete was not still at the start, the marker was not tracked (check the marker plot), the whole start was not in view, wrong IMU axis.

---

## Step 8: Review the result

**Preconditions:** step 7 succeeded.

**Check (sanity, by eye)**
- The event line sits at a visible change in all three plots (acceleration, angular rate, marker position).
- The IMU movement starts or stops at the same time as the marker movement.
- The status line gives the event time in video and IMU and the offset. A large offset is expected only if the IMU and the video started at different times.
- If the match looks wrong: change axis / flip checkboxes and press **Synchronise** again, or re-record.

**Reproducibility:** the data is saved in `data/<name>/` (video, times file, IMU csv). The sync result itself is not stored; reload both files and press Synchronise.

---

## Offline path: load existing files (A and B)

Use this to work on a recording without the hardware.

**A. Load IMU file**
- Preconditions: an Xsens DOT CSV, either phone export (metadata lines, then a header row starting with `PacketCounter`) or SDK export (header row starting with `SampleTimeFine`). Needs columns `SampleTimeFine` (microseconds), `Acc_X/Y/Z`, `Gyr_X/Y/Z`.
- Also: a first all-zero row is dropped (not a measurement). Units are assumed m/s² and deg/s because the files do not contain them.
- Fails with a readable message if the header is not found in the first 50 lines, columns are missing, or no samples exist.

**B. Load video**
- Preconditions: `.mp4`, `.avi` or `.mov` readable by OpenCV; for a webcam recording keep the `.times.csv` next to it with the same name plus `.times.csv`.
- Runs step 6.

Loading either file resets a previous sync. Then press **Synchronise** (step 7).

---

## Quick precondition checklist before every recording

- [ ] `.venv` active, SDK installed, app started from it
- [ ] Sensor charged, on, **not** in the phone app, close to the laptop
- [ ] Marker (ID 42, white margin) mounted on the athlete, fully in view
- [ ] Camera fixed, no other program using it, light OK, **marker found** in the check
- [ ] Correct camera index and IMU address
- [ ] Seconds >= 3 and long enough for the whole movement, plus time to settle at the end
- [ ] Recording name entered (otherwise a timestamp is used)
- [ ] Athlete **still** at the start, then moves; the marker stays in view
- [ ] After recording: do not move the sensor away until the export is done

## Known limits and open points
- Recording works only on Windows (DirectShow camera, DOT PC SDK wheel for Windows, Python 3.10).
- The sync result is not saved to disk yet (planned `storage.py`, optionals O2 to O4).
- IMU units are assumed, not read from the file `[CONFIRM against the Xsens manual]`.
- Which IMU axis and sign show the movement must be confirmed on real recordings (`docs/decisions.md`).
- Marker size and distance, and the minimum camera frame rate for fast starts, are not yet specified.
