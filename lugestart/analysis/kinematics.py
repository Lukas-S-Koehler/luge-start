"""Marker track -> position, velocity, acceleration, optionally in metres (plan 5.2, 5.3).

The raw track has gaps (NaN) and pixel noise. For analysis we build a separate,
clearly smoothed signal: gaps are interpolated, the samples are put on an even time
grid, and a Savitzky-Golay filter gives position and its derivatives in one step
(a local polynomial fit, so the derivative is not noisier than the data allows).
The raw track is never modified.

Metres: if the physical side length of the printed marker is known, the mean
detected marker size in pixels gives a scale in m/px. It is only valid near the
marker plane and for motion roughly parallel to the image plane (a limitation we
state in the app and the video).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import savgol_filter

from ..models import MarkerTrack

MIN_FOUND_FRACTION = 0.3
POLY_ORDER = 3


@dataclass
class Kinematics:
    """Smoothed marker motion on an even time grid (video clock).

    Sled frame, like the IMU: x = direction of travel, y = up (the IMU's z), both
    measured from where the marker was first seen. `unit` is "px" or "m";
    velocities are unit/s, accelerations unit/s^2.
    """

    t_s: np.ndarray
    x: np.ndarray
    y: np.ndarray
    vx: np.ndarray
    vy: np.ndarray
    ax: np.ndarray
    ay: np.ndarray
    unit: str
    m_per_px: float | None

    @property
    def speed(self) -> np.ndarray:
        return np.hypot(self.vx, self.vy)


def sled_frame_xy(track: MarkerTrack, forward_sign: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Marker position in the sled frame (px, NaN where lost): x along the direction of
    travel, y up, from the first tracked position.

    The image has x to the right and y downwards; on the official set-up the sled
    travels to the left (forward_sign = -1, SyncResult.forward_sign). Flipping both
    makes "x" mean the same in the video and the IMU plots, and "up" positive in both."""
    ok = track.found
    if not ok.any():
        return track.x_px.copy(), track.y_px.copy()
    first = int(np.flatnonzero(ok)[0])
    return forward_sign * (track.x_px - track.x_px[first]), -(track.y_px - track.y_px[first])


def metres_per_px(track: MarkerTrack, marker_size_mm: float | None) -> float | None:
    """Scale in metres per pixel from the marker's printed side length, or None if unknown.

    Uses the median detected size so single bad detections do not matter.
    """
    if not marker_size_mm or track.size_px is None:
        return None
    sizes = track.size_px[track.found & ~np.isnan(track.size_px)]
    if len(sizes) == 0 or np.median(sizes) <= 0:
        return None
    return (marker_size_mm / 1000.0) / float(np.median(sizes))


def _odd_window(n_frames: float, minimum: int) -> int:
    n = max(int(round(n_frames)), minimum)
    return n if n % 2 == 1 else n + 1


def kinematics(track: MarkerTrack, marker_size_mm: float | None = None,
               window_s: float = 0.25, forward_sign: int = 1) -> Kinematics:
    """Smoothed position, velocity and acceleration of the marker.

    window_s is the width of the smoothing window: longer is smoother but flattens
    short peaks. Raises ValueError (shown in the GUI) if the marker was seen too rarely.
    """
    ok = track.found
    if ok.mean() < MIN_FOUND_FRACTION:
        raise ValueError(f"marker found in only {int(ok.sum())} of {len(ok)} frames, too few to analyse")
    t0, t1 = float(track.t_s[0]), float(track.t_s[-1])
    n = int(round((t1 - t0) * track.fps)) + 1
    t_s = np.linspace(t0, t1, n)
    x_fwd, y_up = sled_frame_xy(track, forward_sign)
    x = np.interp(t_s, track.t_s[ok], x_fwd[ok])          # gaps filled; ends held at the nearest value
    y = np.interp(t_s, track.t_s[ok], y_up[ok])

    window = _odd_window(window_s * track.fps, POLY_ORDER + 2)
    if window > n:
        raise ValueError(f"video too short for a {window_s:.2f} s smoothing window")
    dt = (t1 - t0) / (n - 1)
    smooth = lambda v, d: savgol_filter(v, window, POLY_ORDER, deriv=d, delta=dt)   # noqa: E731

    scale = metres_per_px(track, marker_size_mm)
    k = scale if scale else 1.0
    return Kinematics(
        t_s=t_s, x=smooth(x, 0) * k, y=smooth(y, 0) * k,
        vx=smooth(x, 1) * k, vy=smooth(y, 1) * k, ax=smooth(x, 2) * k, ay=smooth(y, 2) * k,
        unit="m" if scale else "px", m_per_px=scale)


def agreement(t_a: np.ndarray, a: np.ndarray, t_b: np.ndarray, b: np.ndarray) -> float:
    """Pearson correlation of two signals on their overlapping time range (b resampled onto a).

    Used to validate the sync: marker acceleration and IMU acceleration along the same
    axis should look alike once the timelines are aligned. Returns NaN if they barely overlap
    or one of them is constant.
    """
    inside = (t_a >= t_b[0]) & (t_a <= t_b[-1])
    if inside.sum() < 10:
        return float("nan")
    x, y = a[inside], np.interp(t_a[inside], t_b, b)
    if x.std() == 0 or y.std() == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])
