"""Video file -> MarkerTrack (requirement M2) and webcam recording.

Marker: one ArUco marker (DICT_6X6_250, default ID 42, as in
notebooks/01_ArUco_Marker_Tracking.ipynb). Image coordinates: x to the right,
y downwards, in pixels.

Timing: a webcam's reported fps is often wrong. record_webcam() therefore
writes the real capture time of every frame to <video>.times.csv, and
track_marker() uses those times when the file exists (else the fps stored in
the video file).
"""
from __future__ import annotations

import os
import time
from typing import Callable

import cv2
import numpy as np

from .models import MarkerTrack

ARUCO_DICT = cv2.aruco.DICT_6X6_250
DEFAULT_MARKER_ID = 42


def times_path(video_path: str) -> str:
    return video_path + ".times.csv"


def make_detector() -> "cv2.aruco.ArucoDetector":
    dictionary = cv2.aruco.getPredefinedDictionary(ARUCO_DICT)
    return cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())


def find_marker_centre(detector, frame_bgr, marker_id: int) -> tuple[float, float] | None:
    """Centre (x_px, y_px) of the wanted marker, or None if it is not visible."""
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    corners, ids, _rejected = detector.detectMarkers(gray)
    if ids is None:
        return None
    for marker_corners, found_id in zip(corners, ids.flatten()):
        if int(found_id) == marker_id:
            centre = marker_corners.reshape(-1, 2).mean(axis=0)
            return float(centre[0]), float(centre[1])
    return None


def track_marker(video_path: str, marker_id: int = DEFAULT_MARKER_ID,
                 on_progress: Callable[[int, int], None] | None = None) -> MarkerTrack:
    """Track one ArUco marker through a video.

    Frames where the marker is not found hold NaN. Raises ValueError only if the
    video cannot be opened or has no frames (a lost marker is not an error).
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")
    fps_file = cap.get(cv2.CAP_PROP_FPS)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    detector = make_detector()
    xs, ys = [], []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        centre = find_marker_centre(detector, frame, marker_id)
        xs.append(centre[0] if centre else np.nan)
        ys.append(centre[1] if centre else np.nan)
        if on_progress and len(xs) % 15 == 0:
            on_progress(len(xs), frame_count)
    cap.release()

    n = len(xs)
    if n == 0:
        raise ValueError(f"Video has no frames: {video_path}")

    t_s, fps = _frame_times(video_path, n, fps_file)
    return MarkerTrack(t_s=t_s, x_px=np.array(xs), y_px=np.array(ys), fps=fps, source=video_path)


def _frame_times(video_path: str, n_frames: int, fps_file: float) -> tuple[np.ndarray, float]:
    """Seconds since the first frame: from the sidecar file if it fits, else from fps."""
    sidecar = times_path(video_path)
    if os.path.exists(sidecar):
        t_s = np.loadtxt(sidecar, skiprows=1)
        if len(t_s) == n_frames:
            return t_s - t_s[0], (n_frames - 1) / (t_s[-1] - t_s[0])
    if not fps_file or fps_file <= 0:
        raise ValueError(f"{video_path}: no frame times and the video reports no fps.")
    return np.arange(n_frames) / fps_file, float(fps_file)


def preview_camera(camera_index: int = 0, marker_id: int = DEFAULT_MARKER_ID) -> None:
    """Live camera window that marks the detected marker. Close it with q or Esc.

    Use it before a recording to check position, size and lighting: the marker
    must be completely in view, with a white margin around its black square.
    """
    cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise ValueError(f"Cannot open camera {camera_index}. Is it in use by another program?")
    detector = make_detector()
    window = f"Camera {camera_index}: marker check (q or Esc to close)"
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        centre = find_marker_centre(detector, frame, marker_id)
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
                  on_started: Callable[[], None] | None = None) -> float:
    """Record from a webcam for duration_s seconds. Returns the measured fps.

    Writes the video (mp4) and <video>.times.csv with the capture time of every
    frame in seconds. on_started is called once the first frame has arrived, so
    the caller can start the IMU at the same moment.
    """
    cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)  # DirectShow: faster start on Windows
    if not cap.isOpened():
        raise ValueError(f"Cannot open camera {camera_index}. Is it in use by another program?")
    ok, frame = cap.read()
    if not ok:
        cap.release()
        raise ValueError(f"Camera {camera_index} gave no image.")

    height, width = frame.shape[:2]
    # Provisional fps for the container; the real times go into the sidecar file.
    fps_guess = cap.get(cv2.CAP_PROP_FPS) or 30.0
    writer = cv2.VideoWriter(video_path, cv2.VideoWriter_fourcc(*"mp4v"), fps_guess, (width, height))

    times = []
    if on_started:
        on_started()
    t0 = time.perf_counter()
    while True:
        now = time.perf_counter() - t0
        writer.write(frame)
        times.append(now)
        if now >= duration_s:
            break
        ok, frame = cap.read()
        if not ok:
            break
    cap.release()
    writer.release()

    np.savetxt(times_path(video_path), np.array(times), header="t_s", comments="", fmt="%.6f")
    fps_real = (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else float("nan")
    return fps_real
