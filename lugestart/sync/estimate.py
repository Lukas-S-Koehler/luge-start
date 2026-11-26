"""Event times -> time offset (requirement M3).

Synchronisation is a pure time shift: the shape of the signal stays, only the
timeline moves (lecturers' concept, reference/luge-start-sync-demo.html).
"""
from __future__ import annotations

import dataclasses

import numpy as np

from ..models import Event, ImuRecording, MarkerTrack, SyncResult
from .signals import imu_activity, video_speed


def estimate_offset(video_event: Event, imu_event: Event) -> SyncResult:
    """Offset that makes the two events coincide: t_video = t_imu + offset_s."""
    return SyncResult(
        offset_s=video_event.t_s - imu_event.t_s,
        video_event=video_event,
        imu_event=imu_event,
    )


SEARCH_WINDOW_S = 1.5      # correlation looks this far around the event offset
STEP_S = 1 / 240           # lag resolution of the search
MIN_CORR = 0.5             # below this the signals do not look alike
MIN_MARGIN = 0.05          # peak must beat the best lag outside its own lobe by this
PEAK_LOBE_S = 0.3          # lags this close to the peak belong to the same peak


def _correlation_curve(track: MarkerTrack, imu: ImuRecording, centre_s: float):
    """Pearson correlation of marker speed and IMU activity for each candidate offset."""
    tv, sv = video_speed(track)
    ti, si = imu_activity(imu)
    lags = np.arange(centre_s - SEARCH_WINDOW_S, centre_s + SEARCH_WINDOW_S + STEP_S, STEP_S)
    corr = np.full(len(lags), np.nan)
    for k, lag in enumerate(lags):
        inside = (tv - lag >= ti[0]) & (tv - lag <= ti[-1])      # video frames the IMU covers
        if inside.sum() < 10:
            continue
        a = sv[inside]
        b = np.interp(tv[inside] - lag, ti, si)
        if a.std() == 0 or b.std() == 0:
            continue
        corr[k] = np.corrcoef(a, b)[0, 1]
    return lags, corr


def check_sync(sync: SyncResult, track: MarkerTrack, imu: ImuRecording) -> SyncResult:
    """Cross-check an event-based sync with a correlation of comparable signals.

    The result is "good" when the correlation peak sits within one video frame of the
    event offset, is high enough and clearly beats the best lag outside its own lobe;
    otherwise "doubtful" with a reason in `note`. The offset itself is not changed.
    """
    try:
        lags, corr = _correlation_curve(track, imu, sync.offset_s)
    except ValueError as err:
        return dataclasses.replace(sync, quality="doubtful", note=f"no cross-check: {err}")
    if np.all(np.isnan(corr)):
        return dataclasses.replace(sync, quality="doubtful", note="no cross-check: signals have no overlap or no movement")
    k = int(np.nanargmax(corr))
    far = np.abs(lags - lags[k]) > PEAK_LOBE_S
    second = float(np.nanmax(corr[far])) if np.any(far & ~np.isnan(corr)) else float("-inf")
    peak, margin = float(corr[k]), float(corr[k] - second)
    frame_s = 1.0 / track.fps
    gap = float(lags[k] - sync.offset_s)

    problems = []
    if abs(gap) > frame_s:
        problems.append(f"correlation says {lags[k]:+.2f} s, events say {sync.offset_s:+.2f} s")
    if peak < MIN_CORR:
        problems.append(f"signals alike only {peak:.2f}")
    if margin < MIN_MARGIN:
        problems.append("correlation peak is not unique")
    return dataclasses.replace(
        sync, quality="doubtful" if problems else "good",
        check_offset_s=float(lags[k]), check_corr=peak, check_margin=margin,
        note="; ".join(problems) if problems else f"events and correlation agree within {abs(gap) * 1000:.0f} ms",
    )


def manual_sync(video_t_s: float, imu_t_s: float, track: MarkerTrack, imu: ImuRecording) -> SyncResult:
    """Sync from one landmark the user clicked in both signals (always-available fallback).

    imu_t_s is on the IMU's own clock (not the shifted one). The correlation
    cross-check is still run and reported in `note`, but the quality is
    "manual": the human decision wins and the GUI shows it as such.
    """
    sync = estimate_offset(Event(video_t_s, "manual landmark (video)"),
                           Event(imu_t_s, "manual landmark (IMU)"))
    checked = check_sync(sync, track, imu)
    if checked.check_offset_s is None:
        detail = checked.note
    else:
        detail = f"correlation says {checked.check_offset_s:+.2f} s"
    return dataclasses.replace(checked, quality="manual", note=f"set by hand; {detail}")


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
