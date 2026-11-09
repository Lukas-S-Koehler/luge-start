"""Data contracts shared by all modules.

Every module takes and returns these objects, so the pieces can be written and
tested separately. Units are part of the field names or documented here.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class MarkerTrack:
    """Marker position in every video frame.

    Image coordinates: x to the right, y downwards, both in pixels.
    Frames where the marker was not found hold NaN (never 0).
    """

    t_s: np.ndarray    # (N,) seconds since the first frame
    x_px: np.ndarray   # (N,)
    y_px: np.ndarray   # (N,)
    fps: float         # frames per second used to build t_s
    source: str        # path of the video file


@dataclass
class ImuRecording:
    """IMU samples on the IMU's own clock.

    Column order of acc and gyr is x, y, z in the sensor frame.
    """

    t_s: np.ndarray    # (M,) seconds since the first sample
    acc: np.ndarray    # (M, 3) acceleration, unit in acc_unit
    gyr: np.ndarray    # (M, 3) angular rate, unit in gyr_unit
    acc_unit: str      # e.g. "m/s^2"; read from the file, do not assume
    gyr_unit: str      # e.g. "deg/s"; read from the file, do not assume
    source: str        # path of the IMU file


@dataclass
class Event:
    """A named moment in one signal."""

    t_s: float         # time on the signal's own clock
    label: str         # e.g. "max extension (video)"


@dataclass
class SyncResult:
    """How to move the IMU timeline onto the video timeline.

    t_video = t_imu + offset_s
    """

    offset_s: float
    video_event: Event
    imu_event: Event
