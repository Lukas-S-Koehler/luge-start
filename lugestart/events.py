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

from .models import Event, ImuRecording, MarkerTrack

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
