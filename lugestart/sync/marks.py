"""Pre-marked events of a luge start (requirement O3, automatic part).

After a sync the plots get a few landmarks without any clicking. They are
ordinary Annotations with source="auto" (on the video clock), so they are saved
in the bundle, listed in the Analysis tab and can be renamed or deleted like
hand-set ones.

  movement start   first time the marker gets fast (> 25 % of its fastest pull-back speed)
  max extension    the synchronisation event: latest minimum of x before the final push
  peak speed       fastest marker movement after that; only where the marker was seen

A mark that cannot be found is left out. Nothing is invented.
"""
from __future__ import annotations

import numpy as np

from ..models import Annotation, MarkerTrack, SyncResult
from .events import _smooth

AUTO = "auto"


def auto_marks(track: MarkerTrack, sync: SyncResult | None) -> list[Annotation]:
    """Landmarks found in the video signal, on the video clock, sorted by time."""
    marks: list[Annotation] = []
    speed = _speed_px_s(track)
    t_end = float(track.t_s[-1]) + 1.0
    t_ext = 0.0                  # the push (peak speed) is searched after the extension ...
    t_pull_end = t_end           # ... the pull-back (start of movement) before it
    if sync is not None:
        is_extension = "max extension" in sync.video_event.label
        marks.append(Annotation(sync.video_event.t_s, "max extension" if is_extension else "sync landmark", AUTO))
        if is_extension:
            t_ext = t_pull_end = sync.video_event.t_s

    push = _peak_speed_s(track, speed, t_ext, t_end)
    if push is not None:
        marks.append(Annotation(push, "peak speed", AUTO))
    pull = _peak_speed_s(track, speed, 0.0, t_pull_end)
    if pull is not None:
        start = _movement_start_s(track, speed, pull)
        if start is not None:
            marks.append(Annotation(start, "movement start", AUTO))
    return sorted(marks, key=lambda a: a.t_s)


START_SPEED_FRACTION = 0.25   # "moving" above this share of the pull-back peak speed (hold-still drift is below)


def _reliable(track: MarkerTrack, margin_frames: int = 4) -> np.ndarray:
    """True where the marker was seen in this frame and `margin_frames` either side.

    Next to a gap the speed comes from an interpolated straight line and smoothing,
    which makes it look far too high, so those frames never give a landmark.
    """
    window = np.ones(2 * margin_frames + 1)
    return np.convolve(track.found.astype(float), window, mode="same") >= len(window)


def _speed_px_s(track: MarkerTrack) -> np.ndarray | None:
    """|dx/dt| of the smoothed marker x in px/s (gaps interpolated), None if too little data."""
    x, t = track.x_px.astype(float), track.t_s
    valid = ~np.isnan(x)
    if valid.sum() < 10:
        return None
    xs = np.interp(t, t[valid], x[valid])
    return np.abs(np.gradient(_smooth(xs, 1.0 / track.fps), t))


def _peak_speed_s(track: MarkerTrack, speed: np.ndarray | None, from_s: float, to_s: float) -> float | None:
    """Time of the largest speed in [from_s, to_s), only at frames where the marker was seen."""
    if speed is None:
        return None
    candidates = _reliable(track) & (track.t_s >= from_s) & (track.t_s < to_s)
    if not candidates.any():
        return None
    return float(track.t_s[candidates][np.argmax(speed[candidates])])


def _movement_start_s(track: MarkerTrack, speed: np.ndarray, pull_peak_s: float) -> float | None:
    """First frame (marker seen) whose speed exceeds START_SPEED_FRACTION of the pull-back peak speed."""
    i_peak = int(np.searchsorted(track.t_s, pull_peak_s))
    fast = np.where(_reliable(track)[:i_peak + 1] & (speed[:i_peak + 1] > START_SPEED_FRACTION * speed[i_peak]))[0]
    return float(track.t_s[fast[0]]) if len(fast) else None
