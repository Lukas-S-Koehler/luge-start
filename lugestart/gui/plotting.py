"""Small plot helpers shared by the Measurement and Analysis tabs."""
from __future__ import annotations

import numpy as np

from ..imu.processing import lowpass
from ..models import MarkerTrack

DISPLAY_LOWPASS_HZ = 3.0   # for reading the trend; wheel vibration (about 5-15 Hz) is removed
MIN_LOST_FRAMES = 4        # shorter losses are not shaded


def lost_spans(track: MarkerTrack) -> list[tuple[float, float]]:
    """(start_s, end_s) of every stretch where the marker was not found."""
    lost = ~track.found
    edges = np.flatnonzero(np.diff(np.r_[0, lost.astype(int), 0]))
    spans = []
    for a, b in zip(edges[::2], edges[1::2]):           # lost frames a .. b-1
        if b - a >= MIN_LOST_FRAMES:
            spans.append((float(track.t_s[max(a - 1, 0)]), float(track.t_s[min(b, len(track.t_s) - 1)])))
    return spans


def shade_lost(ax, track: MarkerTrack | None, label: bool = True) -> None:
    """Grey band where the marker was lost (values there are interpolated or missing)."""
    if track is None:
        return
    for k, (a, b) in enumerate(lost_spans(track)):
        ax.axvspan(a, b, color="0.5", alpha=0.15, linewidth=0,
                   label="marker lost" if (label and k == 0) else None)


def raw_and_trend(ax, t_s: np.ndarray, y: np.ndarray, colour: str, label: str, fit_trend: bool = False) -> None:
    """Raw signal thin and pale, its 3 Hz low-pass bold on top (the trend you read).

    fit_trend: scale the y axis to the trend (raw spikes are clipped), for signals
    such as omega where vibration is ten times larger than the movement.
    """
    ax.plot(t_s, y, color=colour, linewidth=0.6, alpha=0.3)
    try:
        trend = lowpass(np.asarray(y, dtype=float), t_s, DISPLAY_LOWPASS_HZ)
    except ValueError:
        trend = y
    ax.plot(t_s, trend, color=colour, linewidth=1.6, label=label)
    if fit_trend and np.ptp(trend) > 0:
        pad = 0.25 * float(np.ptp(trend))
        ax.set_ylim(float(np.min(trend)) - pad, float(np.max(trend)) + pad)
