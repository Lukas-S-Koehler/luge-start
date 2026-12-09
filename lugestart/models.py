"""Data contracts shared by all modules.

Every module takes and returns these objects, so the pieces can be written and
tested separately. Units are part of the field names or documented here.
"""
from __future__ import annotations

from dataclasses import dataclass, field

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
    # Per-frame quality (filled by the tracker; None for tracks built by hand).
    size_px: np.ndarray | None = None   # (N,) mean marker side length, NaN if lost
    method: np.ndarray | None = None    # (N,) how it was found, e.g. "roi:plain"; "" if lost

    @property
    def found(self) -> np.ndarray:
        """(N,) bool, True where the marker was detected."""
        return ~np.isnan(self.x_px)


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
    # Cross-check by correlation (filled by sync.estimate.check_sync).
    quality: str = "unchecked"          # "good", "doubtful" or "unchecked"
    check_offset_s: float | None = None  # best offset found by correlation
    check_corr: float | None = None      # correlation at that offset (-1..1)
    check_margin: float | None = None    # peak minus best correlation elsewhere
    note: str = ""                       # one-line reason, shown in the GUI
    # Sled frame (filled by sync.xcorr / the GUI): which sensor axis points forward, e.g. "-y",
    # and the 3x3 matrix that turns raw sensor axes into sled axes (x forward, y lateral, z up).
    imu_forward: str = ""
    imu_to_sled: list | None = None
    # Direction of travel in the image: +1 if the final push moves the marker to larger
    # image x, -1 to smaller. Video and IMU are both shown with x = direction of travel.
    forward_sign: int = 1


@dataclass
class Annotation:
    """A user marker such as "1st push", on the video clock."""

    t_s: float
    label: str
    source: str = "manual"   # "manual" or "auto"


@dataclass
class Recording:
    """Everything belonging to one recording (what a bundle folder holds).

    Raw inputs are video_path and imu_path; the rest is derived and may be None.
    """

    name: str
    video_path: str
    imu_path: str
    imu: ImuRecording | None = None
    track: MarkerTrack | None = None
    sync: SyncResult | None = None
    annotations: list[Annotation] = field(default_factory=list)
    meta: dict = field(default_factory=dict)   # free notes: operator, camera, marker size ...
