"""Comparable signals from video and IMU, used to cross-check the sync (M3).

Marker speed (px/s) and IMU activity (angular-rate magnitude, deg/s) have different
units, but both are large when the sled moves and near zero when it stands still,
so their *shape* over time can be compared after normalising.
"""
from __future__ import annotations

import numpy as np

from ..models import ImuRecording, MarkerTrack
from .events import _smooth

MIN_VALID_FRACTION = 0.3


def video_speed(track: MarkerTrack) -> tuple[np.ndarray, np.ndarray]:
    """(t_s, speed in px/s) of the marker on the video clock.

    Lost frames are interpolated for this signal only; the raw track is untouched.
    Raises ValueError (shown in the GUI) if the marker was seen too rarely.
    """
    ok = track.found
    if ok.mean() < MIN_VALID_FRACTION:
        raise ValueError(f"marker found in only {ok.sum()} of {len(ok)} frames")
    x = np.interp(track.t_s, track.t_s[ok], track.x_px[ok])
    y = np.interp(track.t_s, track.t_s[ok], track.y_px[ok])
    dt = 1.0 / track.fps
    speed = np.hypot(np.gradient(_smooth(x, dt), track.t_s), np.gradient(_smooth(y, dt), track.t_s))
    return track.t_s, speed


def imu_activity(imu: ImuRecording) -> tuple[np.ndarray, np.ndarray]:
    """(t_s, angular-rate magnitude in the file's gyro unit) on the IMU clock."""
    dt = float(np.median(np.diff(imu.t_s)))
    rate = np.linalg.norm(imu.gyr.astype(float), axis=1)
    return imu.t_s, _smooth(rate, dt, window_s=0.2)
