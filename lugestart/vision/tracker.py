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


def _detect(detector, gray, marker_id: int):
    """(centre_x, centre_y, size_px) of the wanted marker in `gray`, or None."""
    corners, ids, _rejected = detector.detectMarkers(gray)
    if ids is None:
        return None
    for marker_corners, found_id in zip(corners, ids.flatten()):
        if int(found_id) == marker_id:
            pts = marker_corners.reshape(-1, 2)
            centre = pts.mean(axis=0)
            size = float(np.mean(np.linalg.norm(pts - np.roll(pts, 1, axis=0), axis=1)))
            return float(centre[0]), float(centre[1]), size
    return None


_CLAHE = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))


def _search(detector, gray, marker_id: int, thorough: bool):
    """Run the fallback chain on one gray image: (x, y, size_px, method) or None.

    Plain image first, then fallbacks for dark and blurred frames: local contrast
    boost (CLAHE), the same at double size (small marker), a sharpened copy.
    thorough=False stops after the contrast boost (live preview).
    """
    hit = _detect(detector, gray, marker_id)
    if hit:
        return (*hit, "plain")
    boosted = _CLAHE.apply(gray)
    hit = _detect(detector, boosted, marker_id)
    if hit:
        return (*hit, "clahe")
    if not thorough:
        return None
    big = _detect(detector, cv2.resize(boosted, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), marker_id)
    if big:
        return big[0] / 2, big[1] / 2, big[2] / 2, "upscale"
    hit = _detect(detector, cv2.filter2D(boosted, -1, _SHARPEN_KERNEL), marker_id)
    return (*hit, "sharpen") if hit else None


def find_marker(detector, frame_bgr, marker_id: int, thorough: bool = True,
                roi: tuple[float, float, float] | None = None):
    """Find the marker: (x_px, y_px, size_px, method) in full-frame pixels, or None.

    roi=(cx, cy, half_size_px) searches only that square first (much faster, since
    detection cost grows with image area); if nothing is found there the whole frame
    is searched, so a marker that jumped out of the ROI is still recovered.
    """
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    if roi is not None:
        h, w = gray.shape
        cx, cy, half = roi
        x0, x1 = int(max(0, cx - half)), int(min(w, cx + half))
        y0, y1 = int(max(0, cy - half)), int(min(h, cy + half))
        hit = _search(detector, gray[y0:y1, x0:x1], marker_id, thorough)
        if hit:
            return hit[0] + x0, hit[1] + y0, hit[2], "roi:" + hit[3]
    return _search(detector, gray, marker_id, thorough)


def find_marker_centre(detector, frame_bgr, marker_id: int,
                       thorough: bool = True) -> tuple[float, float] | None:
    """Centre (x_px, y_px) of the wanted marker, or None if it is not visible."""
    hit = find_marker(detector, frame_bgr, marker_id, thorough)
    return (hit[0], hit[1]) if hit else None


def _roi_for(hit, prev_hit) -> tuple[float, float, float]:
    """Search square around the last position.

    Half-size: the marker is expected within a few marker sizes plus the distance
    it moved last frame (so fast motion still stays inside), at least 100 px.
    """
    x, y, size, _ = hit
    move = 0.0 if prev_hit is None else float(np.hypot(x - prev_hit[0], y - prev_hit[1]))
    return x, y, max(100.0, 3.0 * size + 2.0 * move)


def track_marker(video_path: str, marker_id: int = DEFAULT_MARKER_ID,
                 on_progress: Callable[[int, int], None] | None = None) -> MarkerTrack:
    """Track one ArUco marker through a video.

    Frames where the marker is not found hold NaN. Raises ValueError only if the
    video cannot be opened or has no frames (a lost marker is not an error).
    While the marker is being followed only a region around it is searched; after a
    loss the next frame searches the whole image again.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")
    fps_file = cap.get(cv2.CAP_PROP_FPS)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    detector = make_detector()
    xs, ys, sizes, methods = [], [], [], []
    hit = prev_hit = None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        roi = _roi_for(hit, prev_hit) if hit else None
        new_hit = find_marker(detector, frame, marker_id, roi=roi)
        prev_hit, hit = (hit if new_hit else None), new_hit
        xs.append(hit[0] if hit else np.nan)
        ys.append(hit[1] if hit else np.nan)
        sizes.append(hit[2] if hit else np.nan)
        methods.append(hit[3] if hit else "")
        if on_progress and len(xs) % 15 == 0:
            on_progress(len(xs), frame_count)
    cap.release()

    n = len(xs)
    if n == 0:
        raise ValueError(f"Video has no frames: {video_path}")

    t_s, fps = _frame_times(video_path, n, fps_file)
    return MarkerTrack(t_s=t_s, x_px=np.array(xs), y_px=np.array(ys), fps=fps, source=video_path,
                       size_px=np.array(sizes), method=np.array(methods))


def _smooth_times(t_s: np.ndarray) -> np.ndarray:
    """Remove read-loop jitter from the recorded frame times.

    The times are taken when the program received a frame, not when the sensor
    exposed it: they wobble by a few ms (measured: std 5 ms, first frames 40 ms)
    around a steady camera clock. A straight line through them is closer to the
    truth. Only done when the line fits to within 1.5 frame periods; a bigger
    deviation means dropped frames or a stall, and then the raw times are kept.
    """
    if len(t_s) < 10:
        return t_s
    n = np.arange(len(t_s))
    slope, offset = np.polyfit(n, t_s, 1)
    line = slope * n + offset
    if np.abs(t_s - line).max() > 1.5 * slope:
        return t_s
    return line - line[0]


def _frame_times(video_path: str, n_frames: int, fps_file: float) -> tuple[np.ndarray, float]:
    """Seconds since the first frame: from the sidecar file if it fits, else from fps."""
    sidecar = times_path(video_path)
    if os.path.exists(sidecar):
        t_s = np.loadtxt(sidecar, skiprows=1)
        if len(t_s) == n_frames:
            return _smooth_times(t_s - t_s[0]), (n_frames - 1) / (t_s[-1] - t_s[0])
    if not fps_file or fps_file <= 0:
        raise ValueError(f"{video_path}: no frame times and the video reports no fps.")
    return np.arange(n_frames) / fps_file, float(fps_file)
