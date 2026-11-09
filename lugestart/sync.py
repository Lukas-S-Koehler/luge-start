"""Event times -> time offset (requirement M3).

Status: STUB.
"""
from __future__ import annotations

from .models import Event, ImuRecording, SyncResult


def estimate_offset(video_event: Event, imu_event: Event) -> SyncResult:
    """Offset that makes the two events coincide: t_video = t_imu + offset_s."""
    raise NotImplementedError("M3: not implemented yet")


def shift_imu(imu: ImuRecording, sync: SyncResult) -> ImuRecording:
    """Return a copy of the IMU data whose time axis is on the video timeline.

    Pure time shift: the signal values must not change.
    """
    raise NotImplementedError("M3: not implemented yet")
