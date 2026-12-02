"""Webcam access: camera check, live preview and recording (Windows, DirectShow).

Writes the video and <video>.times.csv with the real capture time of every
frame (see vision/tracker.py, which reads those times back).
"""
from __future__ import annotations

import threading
import time
from typing import Callable

import cv2
import numpy as np

from ..vision.tracker import DEFAULT_MARKER_ID, find_marker_centre, make_detector, times_path


def open_camera(camera_index: int, short_exposure: bool = False,
                exposure: float = -5) -> "cv2.VideoCapture":
    """Open a webcam (DirectShow). MJPG gives higher frame rates than raw video.

    short_exposure turns auto exposure off and sets a fixed short exposure time
    (DirectShow: value n means 2**n seconds, so -6 is about 16 ms, -7 about 8 ms).
    Short exposure is what reduces motion blur; the image gets darker, so check
    it with "Check camera + marker". Cameras that ignore the setting keep working.
    """
    cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise ValueError(f"Cannot open camera {camera_index}. Is it in use by another program?")
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 60)
    if short_exposure:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)   # 0.25 = manual in DirectShow
        cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
    else:
        # The driver remembers the last manual setting, so switch auto back on explicitly.
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)   # 0.75 = auto in DirectShow
    return cap


def preview_camera(camera_index: int = 0, marker_id: int = DEFAULT_MARKER_ID,
                   short_exposure: bool = False, exposure: float = -5) -> None:
    """Live camera window that marks the detected marker. Close it with q or Esc.

    Use it before a recording to check position, size and lighting: the marker
    must be completely in view, with a white margin around its black square.
    """
    cap = open_camera(camera_index, short_exposure, exposure)
    detector = make_detector()
    window = f"Camera {camera_index}: marker check (q or Esc to close)"
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        centre = find_marker_centre(detector, frame, marker_id, thorough=False)
        if centre:
            cv2.circle(frame, (int(centre[0]), int(centre[1])), 8, (0, 255, 0), 2)
            text, colour = f"marker {marker_id} found at x={centre[0]:.0f} y={centre[1]:.0f}", (0, 200, 0)
        else:
            text, colour = f"marker {marker_id} NOT found: fully in view? white margin?", (0, 0, 255)
        cv2.putText(frame, text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, colour, 2)
        cv2.imshow(window, frame)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27) or cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
            break
    cap.release()
    cv2.destroyAllWindows()


def record_webcam(video_path: str, duration_s: float, camera_index: int = 0,
                  on_started: Callable[[], None] | None = None,
                  on_frame: Callable[[np.ndarray, str, float], None] | None = None,
                  short_exposure: bool = False, exposure: float = -5,
                  ready: "threading.Event | None" = None,
                  abort: "threading.Event | None" = None,
                  countdown_s: int = 0) -> float:
    """Record from a webcam for duration_s seconds. Returns the measured fps.

    Writes the video (mp4) and <video>.times.csv with the capture time of every
    frame in seconds. Phases, each reported through on_frame(frame, phase, value)
    for the live view (it must return quickly):
      "wait"      until `ready` is set (e.g. the IMU is connected); not recorded
      "countdown" countdown_s .. 1, value = seconds left; not recorded
      "rec"       value = seconds recorded so far
    on_started is called once the first recorded frame has arrived, so the
    caller can start the IMU at the same moment. If `abort` is set during the
    wait, a ValueError is raised.
    """
    cap = open_camera(camera_index, short_exposure, exposure)
    try:
        ok, frame = cap.read()
        if not ok:
            raise ValueError(f"Camera {camera_index} gave no image.")

        def show(phase: str, value: float) -> None:
            if on_frame:
                on_frame(frame, phase, value)

        while ready is not None and not ready.is_set():
            show("wait", 0)
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Camera {camera_index} stopped delivering images.")
        if abort is not None and abort.is_set():
            raise ValueError("Recording cancelled.")

        t_count = time.perf_counter()
        frames_counted = 0
        while time.perf_counter() - t_count < countdown_s:
            show("countdown", countdown_s - (time.perf_counter() - t_count))
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Camera {camera_index} stopped delivering images.")
            frames_counted += 1
        counted_s = time.perf_counter() - t_count

        # The countdown frame is old (the driver buffers a few); start on a fresh one.
        ok, frame = cap.read()
        if not ok:
            raise ValueError(f"Camera {camera_index} stopped delivering images.")
        height, width = frame.shape[:2]
        # fps stored in the mp4 so that other players show it at real speed. Do NOT use
        # cap.get(CAP_PROP_FPS): the driver echoes the requested 60 even when the camera
        # delivers 30, which made every video play at 2x. Measure it during the countdown.
        # The exact times still go into the sidecar file.
        fps_guess = frames_counted / counted_s if frames_counted >= 10 else 30.0
        writer = cv2.VideoWriter(video_path, cv2.VideoWriter_fourcc(*"mp4v"), fps_guess, (width, height))
        if not writer.isOpened():
            raise ValueError(f"Cannot write the video file {video_path}. Is the folder writable?")
        times = []
        camera_lost = False
        try:
            if on_started:
                on_started()
            t0 = time.perf_counter()
            while True:
                now = time.perf_counter() - t0
                writer.write(frame)
                times.append(now)
                show("rec", now)
                if now >= duration_s:
                    break
                ok, frame = cap.read()
                if not ok:
                    camera_lost = True
                    break
        finally:
            writer.release()
    finally:
        cap.release()

    # A silently shortened video would look like a normal take and break the sync.
    if camera_lost and times[-1] < 0.9 * duration_s:
        raise ValueError(f"The camera stopped after {times[-1]:.1f} s of {duration_s} s "
                         "(cable, USB hub or another program using it?).")
    np.savetxt(times_path(video_path), np.array(times), header="t_s", comments="", fmt="%.6f")
    return (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else float("nan")
