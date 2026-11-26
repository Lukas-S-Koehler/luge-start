"""Event times -> time offset (requirement M3).

Synchronisation is a pure time shift: the shape of the signal stays, only the
timeline moves (lecturers' concept, reference/luge-start-sync-demo.html).
"""
from __future__ import annotations

import dataclasses

from ..models import Event, ImuRecording, SyncResult


def estimate_offset(video_event: Event, imu_event: Event) -> SyncResult:
    """Offset that makes the two events coincide: t_video = t_imu + offset_s."""
    return SyncResult(
        offset_s=video_event.t_s - imu_event.t_s,
        video_event=video_event,
        imu_event=imu_event,
    )


def shift_imu(imu: ImuRecording, sync: SyncResult) -> ImuRecording:
    """Return a copy of the IMU data whose time axis is on the video timeline.

    Only t_s changes; acc and gyr are copied unchanged. The shifted time can be
    negative (the IMU started before the first video frame).
    """
    return dataclasses.replace(
        imu,
        t_s=imu.t_s + sync.offset_s,
        acc=imu.acc.copy(),
        gyr=imu.gyr.copy(),
    )
