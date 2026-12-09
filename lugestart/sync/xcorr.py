"""Sync by cross-correlating sled acceleration from the video and the IMU (M3).

Why this method (evidence: the 5 official takes, 2026-12-09, docs/decisions.md):
the event methods in events.py need the final push in view, but the marker
leaves the frame during the push, so they found no event or a wrong one.
The rocking phase before the push is always in view and the sled moves along
the image x axis, so

  video: a_video(t) = d^2 x_px / dt^2       (px/s^2, from the tracked marker)
  IMU:   a_imu(t)   = forward acceleration   (m/s^2, one sensor axis)

have the same shape; only scale and the clock offset differ. Both are
low-passed (the IMU is full of wheel vibration, the derivative amplifies
camera jitter), then the lag with the highest Pearson correlation wins.
Sync stays a pure time shift: t_video = t_imu + offset_s.

On the official set-up the forward axis is -acc_y (all 5 takes, r 0.73-0.89,
offset -0.06 to -0.13 s). The synthetic sample uses +acc_x. "auto" tries x and y
with both signs (z carries gravity on a flat-mounted sensor, so it is never forward).
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, filtfilt

from ..models import Event, ImuRecording, MarkerTrack, SyncResult

FS_HZ = 100.0            # common resampling rate for both signals
LOWPASS_HZ = 2.0         # rocking is about 0.3-1 Hz; wheel vibration is far above 2 Hz
MAX_JUMP_PX = 25.0       # marker moving more than this between frames = a false hit
MAX_GAP_FRAMES = 3       # lost frames bridged by interpolation inside a segment
EDGE_TRIM_S = 0.2        # filter and derivative edge effects at both segment ends
MIN_SEGMENT_S = 2.0      # need at least this much clean tracking
MIN_OVERLAP = 0.8        # share of the video segment the IMU must cover at a lag
MIN_CORR = 0.6           # below this the signals do not look alike
MIN_MARGIN = 0.05        # best lag must beat the best lag outside its own peak by this
PEAK_LOBE_S = 0.3        # lags this close to the best one belong to the same peak
TIE_CORR = 0.03          # in auto mode, candidates this close to the best count as a tie
AXES = {"x": 0, "y": 1, "z": 2}


def _lowpass(y: np.ndarray) -> np.ndarray:
    b, a = butter(2, LOWPASS_HZ / (FS_HZ / 2))
    return filtfilt(b, a, y)


def clean_segment(track: MarkerTrack) -> tuple[int, int]:
    """(first, last) frame index of the longest stretch of plausible tracking.

    A stretch ends at a gap longer than MAX_GAP_FRAMES or at a jump larger than
    MAX_JUMP_PX per frame (a false detection, e.g. after the sled left the frame).
    """
    idx = np.flatnonzero(track.found)
    if len(idx) < 2:
        raise ValueError("marker found in fewer than 2 frames")
    step = np.diff(idx)
    dist = np.hypot(np.diff(track.x_px[idx]), np.diff(track.y_px[idx]))
    breaks = np.flatnonzero((step > MAX_GAP_FRAMES + 1) | (dist > MAX_JUMP_PX * step))
    starts = np.r_[0, breaks + 1]
    ends = np.r_[breaks, len(idx) - 1]
    k = int(np.argmax(track.t_s[idx[ends]] - track.t_s[idx[starts]]))
    return int(idx[starts[k]]), int(idx[ends[k]])


def video_acceleration(track: MarkerTrack) -> tuple[np.ndarray, np.ndarray]:
    """(t_s on the video clock, a in px/s^2) along image x, from the clean segment."""
    first, last = clean_segment(track)
    t, x = track.t_s[first:last + 1], track.x_px[first:last + 1]
    ok = ~np.isnan(x)
    tv = np.arange(t[0], t[-1], 1 / FS_HZ)
    if tv[-1] - tv[0] < MIN_SEGMENT_S + 2 * EDGE_TRIM_S:
        raise ValueError(f"clean marker tracking only {t[-1] - t[0]:.1f} s long")
    xv = _lowpass(np.interp(tv, t[ok], x[ok]))
    a = np.gradient(np.gradient(xv, 1 / FS_HZ), 1 / FS_HZ)
    keep = (tv >= tv[0] + EDGE_TRIM_S) & (tv <= tv[-1] - EDGE_TRIM_S)
    return tv[keep], a[keep]


def imu_acceleration(imu: ImuRecording, axis: str, sign: int) -> tuple[np.ndarray, np.ndarray]:
    """(t_s on the IMU clock, sign * low-passed acc on one axis, mean removed)."""
    tg = np.arange(imu.t_s[0], imu.t_s[-1], 1 / FS_HZ)
    a = _lowpass(np.interp(tg, imu.t_s, imu.acc[:, AXES[axis]].astype(float)))
    return tg, sign * (a - a.mean())


def _correlation_curve(tv, av, tg, ag):
    """Correlation for every lag; lag = t_imu - t_video of the same moment."""
    lags = np.arange(tg[0] - tv[0] - (1 - MIN_OVERLAP) * (tv[-1] - tv[0]),
                     tg[-1] - tv[0], 1 / FS_HZ)
    corr = np.full(len(lags), np.nan)
    for k, lag in enumerate(lags):
        b = np.interp(tv + lag, tg, ag, left=np.nan, right=np.nan)
        m = ~np.isnan(b)
        if m.mean() >= MIN_OVERLAP and b[m].std() > 0:
            corr[k] = np.corrcoef(av[m], b[m])[0, 1]
    return lags, corr


def xcorr_sync(track: MarkerTrack, imu: ImuRecording, axis: str = "auto", sign: int = 1) -> SyncResult:
    """Offset from the best correlation of video and IMU acceleration.

    axis "x", "y" or "z" uses that axis with `sign`; "auto" tries x and y, both signs, and, on
    a tie (within TIE_CORR), takes the one with the smallest offset, because our
    recorder starts camera and IMU together. Raises ValueError if nothing fits.
    """
    tv, av = video_acceleration(track)
    candidates = [(axis, sign)] if axis != "auto" else [(a, s) for a in ("x", "y") for s in (1, -1)]
    results = []
    for ax, sg in candidates:
        tg, ag = imu_acceleration(imu, ax, sg)
        lags, corr = _correlation_curve(tv, av, tg, ag)
        if np.all(np.isnan(corr)):
            continue
        k = int(np.nanargmax(corr))
        far = np.abs(lags - lags[k]) > PEAK_LOBE_S
        second = float(np.nanmax(corr[far])) if np.any(far & ~np.isnan(corr)) else -1.0
        results.append((float(corr[k]), float(lags[k]), float(corr[k]) - second, ax, sg))
    if not results:
        raise ValueError("video and IMU recordings do not overlap")
    best_r = max(r[0] for r in results)
    ties = [r for r in results if r[0] >= best_r - TIE_CORR]
    r, lag, margin, ax, sg = min(ties, key=lambda r: abs(r[1]))

    i_peak = int(np.argmax(np.abs(av)))           # strongest pull or brake in the video
    video_event = Event(float(tv[i_peak]), "peak acceleration (video)")
    imu_event = Event(float(tv[i_peak] + lag), f"peak acceleration (IMU, {'-' if sg < 0 else '+'}acc {ax})")
    problems = []
    if r < MIN_CORR:
        problems.append(f"signals alike only {r:.2f}")
    if margin < MIN_MARGIN:
        problems.append("correlation peak is not unique")
    detail = f"{'-' if sg < 0 else '+'}acc_{ax}, r = {r:.2f}, {tv[-1] - tv[0]:.1f} s of video"
    return SyncResult(
        offset_s=-lag, imu_forward=f"{'-' if sg < 0 else '+'}{ax}", video_event=video_event, imu_event=imu_event,
        quality="doubtful" if problems else "good",
        check_offset_s=-lag, check_corr=r, check_margin=margin,
        note=("; ".join(problems) + f" ({detail})") if problems else f"acceleration correlation: {detail}",
    )
