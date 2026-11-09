"""Find the physical event that appears in both signals (needed for M3).

Status: STUB. See reference/luge-start-sync-demo.html for the lecturers'
concept: the event is the latest local minimum of x before the final push.
"""
from __future__ import annotations

from .models import Event, ImuRecording, MarkerTrack


def find_event_video(track: MarkerTrack) -> Event:
    """Maximum-extension event in the video signal.

    Plan: fill NaN gaps by interpolation, smooth x(t) (e.g. Savitzky-Golay or a
    low-pass), then find the latest local minimum before the final push
    (scipy.signal.find_peaks on -x is one option). Check the sign of x against
    the camera orientation on real data.
    """
    raise NotImplementedError("M3: not implemented yet")


def find_event_imu(imu: ImuRecording) -> Event:
    """The same physical moment seen by the IMU (turning point of the movement).

    Plan: decide on real data which channel shows it clearly (acceleration or
    angular rate), smooth it, detect the extremum. Record the choice and why in
    docs/decisions.md.
    """
    raise NotImplementedError("M3: not implemented yet")
