"""Compare two starts (requirement O4, candidate for O7): the same signal from two recordings
on one time axis, aligned on a landmark.

Alignment: each recording has its own video clock. The sync landmark (max extension or the
still-phase event found in M3) is the same physical moment of the start in both, so
subtracting it from each clock puts the two starts on top of each other. Without a sync
the recording's first frame is the reference, and the window says so.

Signals with different units (pixels vs metres) are not comparable by value; they are
normalised so only the shape is compared, and the window says so.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..sync.xcorr import travel_sign
from ..imu.processing import linear_acc_xz, lowpass, pitch_deg
from ..models import ImuRecording, MarkerTrack, SyncResult
from ..sync.estimate import shift_imu
from .kinematics import Kinematics, kinematics

IMU_LOWPASS_HZ = 8.0


@dataclass
class Take:
    """One recording prepared for comparison (everything on the video clock)."""

    name: str
    kin: Kinematics | None
    imu: ImuRecording | None        # already shifted onto the video clock when synced
    pitch: np.ndarray | None
    ref_s: float                    # landmark time on the video clock
    synced: bool


def make_take(name: str, track: MarkerTrack | None, imu: ImuRecording | None, sync: SyncResult | None,
              marker_size_mm: float | None = None) -> Take:
    """Build a Take. A track too poor to analyse just leaves the marker signals out."""
    kin = None
    if track is not None:
        try:
            kin = kinematics(track, marker_size_mm, forward_sign=travel_sign(track, sync))
        except ValueError:
            kin = None
    shifted = shift_imu(imu, sync) if (imu is not None and sync is not None) else imu
    start = float(track.t_s[0]) if track is not None else 0.0
    return Take(name=name, kin=kin, imu=shifted, pitch=pitch_deg(imu) if imu is not None else None,
                ref_s=sync.video_event.t_s if sync is not None else start, synced=sync is not None)


def signal_names(take: Take) -> list[str]:
    names = []
    if take.kin is not None:
        names += ["marker x", "marker speed", "marker acceleration x"]
    if take.imu is not None:
        names += ["IMU acc x (gravity removed)", "IMU acc z (gravity removed)",
                  "IMU omega (gyro y)", "IMU alpha (pitch)"]
    return names


def get_signal(take: Take, name: str) -> tuple[np.ndarray, np.ndarray, str]:
    """(t_s on the video clock, values, unit). Raises ValueError if the take lacks that signal."""
    kin, imu = take.kin, take.imu
    if name.startswith("marker"):
        if kin is None:
            raise ValueError(f"{take.name}: marker data missing or too poor")
        if name == "marker x":
            return kin.t_s, kin.x, kin.unit
        if name == "marker speed":
            return kin.t_s, kin.speed, f"{kin.unit}/s"
        if name == "marker acceleration x":
            return kin.t_s, kin.ax, f"{kin.unit}/s^2"
    elif imu is not None:
        if name.startswith("IMU acc"):
            col = 0 if " x " in name else 1
            lin = linear_acc_xz(imu, take.pitch)[:, col]
            return imu.t_s, lowpass(lin, imu.t_s, IMU_LOWPASS_HZ), "m/s^2"
        if name == "IMU omega (gyro y)":
            return imu.t_s, imu.gyr[:, 1], imu.gyr_unit
        if name == "IMU alpha (pitch)":
            return imu.t_s, take.pitch, "deg"
    elif name.startswith("IMU"):
        raise ValueError(f"{take.name}: no IMU data")
    raise ValueError(f"unknown signal: {name}")


def aligned(take: Take, name: str, use_landmark: bool) -> tuple[np.ndarray, np.ndarray, str]:
    """The signal with time measured from the landmark (or from the first frame)."""
    t, y, unit = get_signal(take, name)
    return t - (take.ref_s if use_landmark else (take.kin.t_s[0] if take.kin is not None else t[0])), y, unit


def comparable(unit_a: str, unit_b: str) -> bool:
    """Values can be compared directly only if the units match."""
    return unit_a == unit_b
