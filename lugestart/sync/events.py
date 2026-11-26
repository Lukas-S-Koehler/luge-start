"""Find the physical event that appears in both signals (needed for M3).

Concept from the lecturers' demo (reference/luge-start-sync-demo.html): the
event is the latest local minimum of x before the final push, which is the
moment of maximum extension. At that moment the velocity crosses zero.

  video: smoothed marker x(t)  -> latest local minimum before the final push
  IMU:   velocity-like signal  -> upward zero crossing just before the final push

The IMU part is a first version. Which axis shows the movement, and whether the
sign is right, must be checked on a real recording [CONFIRM] (docs/decisions.md).
"""
from __future__ import annotations

import numpy as np
from scipy.integrate import cumulative_trapezoid
from scipy.signal import find_peaks, savgol_filter

from ..models import Event, ImuRecording, MarkerTrack

SMOOTH_WINDOW_S = 0.3        # Savitzky-Golay window; removes camera jitter
MIN_VALID_FRACTION = 0.3     # need the marker in at least this share of the frames
PUSH_FRACTION = 0.5          # "final push" = rise of at least half of the total range
IMU_AXES = {"x": 0, "y": 1, "z": 2}


def _odd_window(n_samples: int, window_s: float, dt_s: float) -> int:
    window = max(5, int(round(window_s / dt_s)))
    window += (window + 1) % 2                      # must be odd
    return min(window, n_samples - (1 - n_samples % 2))


def _smooth(y: np.ndarray, dt_s: float, window_s: float = SMOOTH_WINDOW_S) -> np.ndarray:
    return savgol_filter(y, _odd_window(len(y), window_s, dt_s), 2)


def _latest_minimum_before_push(t_s: np.ndarray, y: np.ndarray) -> int:
    """Index of the latest local minimum of y that is followed by the final push.

    Final push = afterwards y rises by at least PUSH_FRACTION of its total range.
    Small wiggles (prominence below 5 % of the range) are not minima.
    """
    span = y.max() - y.min()
    if span <= 0:
        raise ValueError("signal is flat, no event can be found")
    minima, _ = find_peaks(-y, prominence=0.05 * span)
    candidates = [i for i in minima if y[i:].max() - y[i] >= PUSH_FRACTION * span]
    if not candidates:
        raise ValueError("no minimum followed by a final push was found")
    return int(candidates[-1])


def find_event_video(track: MarkerTrack, mirror_x: bool = False) -> Event:
    """Maximum-extension event in the video signal (time on the video clock).

    mirror_x: set True if the push moves towards smaller x in the image.
    Raises ValueError (shown in the GUI) if the marker was seen too rarely.
    """
    x = track.x_px.astype(float)
    valid = ~np.isnan(x)
    if valid.mean() < MIN_VALID_FRACTION:
        raise ValueError(
            f"marker found in only {valid.sum()} of {len(x)} frames, cannot find the event"
        )
    x = np.interp(track.t_s, track.t_s[valid], x[valid])   # fill gaps from lost frames
    if mirror_x:
        x = -x
    xs = _smooth(x, 1.0 / track.fps)
    i = _latest_minimum_before_push(track.t_s, xs)
    return Event(t_s=float(track.t_s[i]), label="max extension (video)")


def find_event_imu(imu: ImuRecording, axis: str = "x", mirror: bool = False) -> Event:
    """The same moment seen by the IMU (time on the IMU clock).

    Builds a velocity-like signal v = integral of the acceleration along one
    axis (mean removed), then takes the last upward zero crossing before v
    reaches its maximum (the final push). Integration drifts, so this is only
    used over the few seconds of a start and only to find ONE moment.
    """
    dt_s = float(np.median(np.diff(imu.t_s)))
    a = imu.acc[:, IMU_AXES[axis]].astype(float)
    a = _smooth(a - a.mean(), dt_s, window_s=0.1)
    v = cumulative_trapezoid(a, imu.t_s, initial=0.0)
    if mirror:
        v = -v

    i_push = int(np.argmax(v))
    before = v[:i_push + 1]
    upward = np.where((before[:-1] < 0) & (before[1:] >= 0))[0]
    if len(upward) == 0:
        raise ValueError(f"no upward zero crossing of the velocity before the push (axis {axis})")
    i = int(upward[-1])
    return Event(t_s=float(imu.t_s[i]), label=f"turning point (IMU, acc {axis})")


# ---- still-phase events: "marker stands still" -> "movement starts/stops" ----
# Needs no complete start in view: only the moment the sled leaves (onset) or
# comes to rest (settle) has to be seen, in the video and in the IMU alike.

VIDEO_STILL_PX_S = 25.0      # marker slower than this counts as standing still
IMU_STILL_DEG_S = 10.0       # |angular rate| below this counts as standing still
MIN_STILL_S = 0.5            # a still phase must last at least this long
MAX_GAP_S = 0.3              # marker lost longer than this is NOT treated as still
ONSET_START_S = 1.0          # an "onset" still phase must begin this close to the recording start
IMU_TAIL_S = 1.0             # last IMU second is ignored (the sensor spikes when it stops)


def _still_segments(t_s: np.ndarray, still: np.ndarray, min_s: float = MIN_STILL_S) -> list[tuple[float, float]]:
    """(start_s, end_s) of every run of True in `still` lasting at least min_s."""
    segments, start = [], None
    for i, flag in enumerate(still):
        if flag and start is None:
            start = i
        if start is not None and (not flag or i == len(still) - 1):
            if t_s[i] - t_s[start] >= min_s:
                segments.append((float(t_s[start]), float(t_s[i])))
            start = None
    return segments


def _pick_edge(segments: list[tuple[float, float]], edge: str, what: str) -> float:
    if edge == "onset":
        if not segments or segments[0][0] > ONSET_START_S:
            raise ValueError(f"{what}: no still phase at the start, so no movement onset")
        if segments[0][1] - segments[0][0] < MIN_STILL_S:
            raise ValueError(f"{what}: start phase too short")
        return segments[0][1]
    if edge == "settle":
        if not segments:
            raise ValueError(f"{what}: no still phase found")
        return segments[-1][0]
    raise ValueError(f"unknown edge {edge!r}")


def find_still_event_video(track: MarkerTrack, edge: str = "onset") -> Event:
    """Moment the marker leaves ("onset") or reaches ("settle") its resting position.

    Speed is taken only between frames where the marker was seen; a longer
    gap (marker lost, usually because it moves fast) counts as moving.
    """
    x, t = track.x_px.astype(float), track.t_s
    valid = ~np.isnan(x)
    if valid.sum() < 10:
        raise ValueError("video: marker seen in too few frames")
    idx = np.where(valid)[0]
    dt = np.diff(t[idx])
    v = np.abs(np.diff(x[idx])) / dt
    # a pair of seen frames is "still" when slow and not separated by a long gap
    ok_pair = (v < VIDEO_STILL_PX_S) & (dt <= MAX_GAP_S)
    # both frames of a still pair are still; smooth by requiring the pair
    still = np.zeros(len(x), dtype=bool)
    still[idx[:-1][ok_pair]] = True
    still[idx[1:][ok_pair]] = True
    # frames inside a short gap between two still frames stay still
    for a, b in zip(idx[:-1], idx[1:]):
        if b - a > 1 and t[b] - t[a] <= MAX_GAP_S and still[a] and still[b]:
            still[a:b + 1] = True
    s = _pick_edge(_still_segments(t, still), edge, "video")
    return Event(t_s=s, label=f"{edge} (video, marker still)")


def find_still_event_imu(imu: ImuRecording, edge: str = "onset") -> Event:
    """Same moment in the IMU: the angular rate magnitude leaves / reaches ~0."""
    dt_s = float(np.median(np.diff(imu.t_s)))
    rate = np.linalg.norm(imu.gyr.astype(float), axis=1)
    k = max(3, int(round(0.2 / dt_s)))
    rate = np.array([np.median(rate[max(0, i - k):i + k + 1]) for i in range(len(rate))])
    keep = imu.t_s <= imu.t_s[-1] - IMU_TAIL_S
    t, still = imu.t_s[keep], (rate < IMU_STILL_DEG_S)[keep]
    s = _pick_edge(_still_segments(t, still), edge, "IMU")
    return Event(t_s=s, label=f"{edge} (IMU, sensor still)")
