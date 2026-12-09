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
from scipy.signal import butter, filtfilt, find_peaks, savgol_filter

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
EXT_SMOOTH_FRAMES = 9    # Savitzky-Golay window (frames) before looking for turning points
EXT_PROMINENCE = 0.05    # a turning point must stand out by 5 % of the x range
EXT_EDGE_FRAMES = 3      # turning points this close to a tracking gap are not trusted
PUSH_WINDOW_S = 1.5            # the push is the biggest acceleration this long after max extension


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
        # Margin: best peak minus the next-best *other* peak (the rocking repeats, so
        # side peaks exist; a near-tie would mean the shift is ambiguous).
        peaks, _ = find_peaks(np.nan_to_num(corr, nan=-1.0))
        others = [corr[p] for p in peaks if abs(lags[p] - lags[k]) > PEAK_LOBE_S]
        second = float(max(others)) if others else -1.0
        results.append((float(corr[k]), float(lags[k]), float(corr[k]) - second, ax, sg))
    if not results:
        raise ValueError("video and IMU recordings do not overlap")
    best_r = max(r[0] for r in results)
    ties = [r for r in results if r[0] >= best_r - TIE_CORR]
    r, lag, margin, ax, sg = min(ties, key=lambda r: abs(r[1]))

    # The offset comes from the whole curve; the event is only the landmark shown in the
    # plots: maximum extension if it can be found, else the strongest acceleration.
    t_ext = max_extension_s(track)
    if t_ext is not None:
        video_event = Event(t_ext, "max extension (video)")
    else:
        video_event = Event(float(tv[int(np.argmax(np.abs(av)))]), "peak acceleration (video)")
    imu_event = Event(video_event.t_s + lag, f"{video_event.label.split(' (')[0]} (IMU clock)")
    problems = []
    if r < MIN_CORR:
        problems.append(f"signals alike only {r:.2f}")
    if margin < MIN_MARGIN:
        problems.append("correlation peak is not unique")
    detail = f"{'-' if sg < 0 else '+'}acc_{ax} vs image x, r = {r:.3f} over {tv[-1] - tv[0]:.1f} s of video"
    forward = _forward_sign(track, imu, ax, sg, lag, t_ext)
    return SyncResult(forward_sign=forward,
        offset_s=-lag, imu_forward=f"{'-' if sg < 0 else '+'}{ax}", video_event=video_event, imu_event=imu_event,
        quality="doubtful" if problems else "good",
        check_offset_s=-lag, check_corr=r, check_margin=margin,
        note=("; ".join(problems) + f" ({detail})") if problems else f"acceleration correlation: {detail}",
    )


def _forward_sign(track: MarkerTrack, imu: ImuRecording, axis: str, sign: int, lag_s: float,
                  t_ext: float | None) -> int:
    """Direction of travel in the image (+1: to larger x). The final push defines "forward".

    From the marker if it is seen again after the push. Otherwise from the IMU: the
    biggest acceleration within PUSH_WINDOW_S after max extension is the push; `axis`
    and `sign` give the IMU acceleration along image +x, `lag_s` its clock offset.
    On all 10 official takes both sources agree (push to smaller x)."""
    seen = push_direction(track)
    if seen is not None:
        return seen
    t_g, a_g = imu_acceleration(imu, axis, sign)
    t_video = t_g - lag_s
    window = (t_video >= t_ext) & (t_video <= t_ext + PUSH_WINDOW_S) if t_ext is not None else np.ones_like(t_video, bool)
    if window.sum() < 5:
        return 1
    seg = a_g[window]
    return 1 if seg[int(np.argmax(np.abs(seg)))] > 0 else -1


def travel_sign(track: MarkerTrack, sync: SyncResult | None = None) -> int:
    """Direction of travel in the image (+1: larger x) for plotting: from the correlation
    sync if there is one, else from the marker, else +1."""
    if sync is not None and sync.imu_forward:
        return sync.forward_sign
    return push_direction(track) or 1


def matched_window_s(track: MarkerTrack) -> float:
    """Length of the video stretch the correlation compared (clean tracking minus the trimmed edges)."""
    first, last = clean_segment(track)
    return max(float(track.t_s[last] - track.t_s[first]) - 2 * EDGE_TRIM_S, 0.0)


def forward_axis(sync: SyncResult) -> str:
    """The IMU axis pointing in the direction of travel, e.g. "+y" (imu_forward follows image +x)."""
    if not sync.imu_forward or sync.forward_sign > 0:
        return sync.imu_forward
    return ("+" if sync.imu_forward.startswith("-") else "-") + sync.imu_forward[-1]


def _turning_points(track: MarkerTrack, frames: np.ndarray, span: float, want: str | None) -> list[int]:
    """Frame indices of the turning points of x (maxima and/or minima) in `frames`.

    Each run of consecutive tracked frames is smoothed on its own (no interpolation
    across gaps); points next to a gap are not trusted.
    """
    turns = []
    for run in np.split(frames, np.flatnonzero(np.diff(frames) > 1) + 1):
        if len(run) < EXT_SMOOTH_FRAMES:
            continue
        xs = savgol_filter(track.x_px[run], EXT_SMOOTH_FRAMES, 2)
        for kind, sign in (("max", 1), ("min", -1)):
            if want in (None, kind):
                peaks, _ = find_peaks(sign * xs, prominence=EXT_PROMINENCE * span)
                turns += [int(run[p]) for p in peaks if EXT_EDGE_FRAMES <= p < len(run) - EXT_EDGE_FRAMES]
    return sorted(turns)


def _push_split(track: MarkerTrack) -> tuple[np.ndarray, int] | None:
    """Tracked frame indices and the position k in them where the final push starts.

    The marker is usually lost in the push (motion blur). The push gap is the first
    tracking gap after which x never turns back (no turning point any more); if there
    is none, the push happens after the marker was last seen (k = last index).
    """
    idx = np.flatnonzero(track.found)
    if len(idx) < EXT_SMOOTH_FRAMES:
        return None
    span = float(np.nanmax(track.x_px) - np.nanmin(track.x_px))
    if span <= 0:
        return None
    gaps = np.flatnonzero(np.diff(idx) > MAX_GAP_FRAMES + 1)      # gap after position k
    for k in gaps:
        if not _turning_points(track, idx[k + 1:], span, None):
            return idx, int(k)
    return idx, len(idx) - 1


def push_direction(track: MarkerTrack) -> int | None:
    """+1 if the final push moves the marker to larger image x, -1 to smaller, None if unseen.

    Known only if the marker is seen again after the push gap."""
    split = _push_split(track)
    if split is None:
        return None
    idx, k = split
    if k + 1 >= len(idx):
        return None
    return 1 if track.x_px[idx[k + 1]] > track.x_px[idx[k]] else -1


def max_extension_s(track: MarkerTrack) -> float | None:
    """Time of maximum extension: the last turning point of x before the final push.

    If the push direction is known, only turning points of the opposite kind count
    (push to smaller x: the furthest point back is a maximum).
    """
    split = _push_split(track)
    if split is None:
        return None
    idx, k_push = split
    span = float(np.nanmax(track.x_px) - np.nanmin(track.x_px))
    direction = push_direction(track)
    want = None if direction is None else ("max" if direction < 0 else "min")
    turns = _turning_points(track, idx[:k_push + 1], span, want)
    return float(track.t_s[turns[-1]]) if turns else None
