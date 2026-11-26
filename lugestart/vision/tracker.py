"""Video file -> MarkerTrack (requirement M2).

Marker: one ArUco marker (DICT_6X6_250, default ID 42, as in
notebooks/01_ArUco_Marker_Tracking.ipynb). Image coordinates: x to the right,
y downwards, in pixels.

Timing: a webcam's reported fps is often wrong. record.webcam.record_webcam() therefore
writes the real capture time of every frame to <video>.times.csv, and
track_marker() uses those times when the file exists (else the fps stored in
the video file).
"""
from __future__ import annotations

import os
from typing import Callable

import cv2
import numpy as np

from ..models import MarkerTrack

ARUCO_DICT = cv2.aruco.DICT_6X6_250
DEFAULT_MARKER_ID = 42


def times_path(video_path: str) -> str:
    return video_path + ".times.csv"


def make_detector() -> "cv2.aruco.ArucoDetector":
    """Detector tuned for a fast-moving marker (motion blur smears the edges)."""
    dictionary = cv2.aruco.getPredefinedDictionary(ARUCO_DICT)
    params = cv2.aruco.DetectorParameters()
    params.adaptiveThreshWinSizeMin = 3
    params.adaptiveThreshWinSizeMax = 53      # default 23: more thresholds tried
    params.adaptiveThreshWinSizeStep = 6
    params.polygonalApproxAccuracyRate = 0.05  # default 0.03: tolerate wobbly blurred edges
    params.minMarkerPerimeterRate = 0.02
    params.errorCorrectionRate = 0.8          # default 0.6: accept more blurred bits
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    return cv2.aruco.ArucoDetector(dictionary, params)


_SHARPEN_KERNEL = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)


def _detect(detector, gray, marker_id: int) -> tuple[float, float] | None:
    corners, ids, _rejected = detector.detectMarkers(gray)
    if ids is None:
        return None
    for marker_corners, found_id in zip(corners, ids.flatten()):
        if int(found_id) == marker_id:
            centre = marker_corners.reshape(-1, 2).mean(axis=0)
            return float(centre[0]), float(centre[1])
    return None


_CLAHE = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))


def find_marker_centre(detector, frame_bgr, marker_id: int,
                       thorough: bool = True) -> tuple[float, float] | None:
    """Centre (x_px, y_px) of the wanted marker, or None if it is not visible.

    Tries the plain image first, then fallbacks for dark and blurred frames:
    local contrast boost (CLAHE), the same at double size (small marker),
    a sharpened copy. thorough=False stops after the contrast boost (live preview).
    """
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    centre = _detect(detector, gray, marker_id)
    if centre is not None:
        return centre
    boosted = _CLAHE.apply(gray)
    centre = _detect(detector, boosted, marker_id)
    if centre is not None or not thorough:
        return centre
    big = _detect(detector, cv2.resize(boosted, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), marker_id)
    if big is not None:
        return big[0] / 2, big[1] / 2
    return _detect(detector, cv2.filter2D(boosted, -1, _SHARPEN_KERNEL), marker_id)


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
