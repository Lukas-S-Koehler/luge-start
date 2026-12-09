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
        ax.axvspan(a, b, facecolor="none", edgecolor="#9a9a9a", hatch="////", linewidth=0,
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


# ---- one visual language for both tabs ------------------------------------
# Colour = quantity, the same in every plot: x (direction of travel) blue, z (up) orange,
# pitch green, pitch rate purple. Where video and IMU show the same quantity, colour = source.
# Black is reserved for the time cursor, dark grey dashes for the sync landmark.
COLOUR = {
    "x": "#1f5fa8", "z": "#d9822b", "pitch": "#2e8b57", "rate": "#7b3fa0",
    "video": "#1f5fa8", "imu": "#b03a2e", "cursor": "black", "landmark": "#444444",
    "user_mark": "#0a9396", "zero": "#888888", "caption": "#333333",
}
# Background of the phases of a start (light, so the signals stay readable on top).
PHASE_COLOUR = {"rest": "#ffffff", "rocking": "#eaf1fb", "push": "#fde9d6", "glide": "#f4f4f4"}
LIMIT_MARGIN = 1.3   # y-limits: 30 % above the largest filtered value


def trend(t_s: np.ndarray, y: np.ndarray, cutoff_hz: float = DISPLAY_LOWPASS_HZ) -> np.ndarray:
    """The low-passed signal that is read in the plots (vibration removed, no time shift)."""
    try:
        return lowpass(np.asarray(y, dtype=float), t_s, cutoff_hz)
    except ValueError:
        return np.asarray(y, dtype=float)


def plot_signal(ax, t_s: np.ndarray, y: np.ndarray, colour: str, label: str | None,
                show_raw: bool = True, symmetric: bool = True) -> np.ndarray:
    """Raw signal faint, its low-pass bold, y-limits from the bold line (raw spikes are clipped).

    Why: on the sled the wheel vibration is 5-10 times larger than the movement, so limits
    taken from the raw signal squash the part we want to read. Returns the trend."""
    smooth = trend(t_s, y)
    if show_raw:
        ax.plot(t_s, y, color=colour, linewidth=0.5, alpha=0.18)
    ax.plot(t_s, smooth, color=colour, linewidth=1.7, label=label)
    fit_limits(ax, smooth, symmetric)
    return smooth


def fit_limits(ax, *signals: np.ndarray, symmetric: bool = True, minimum: float = 1e-3) -> None:
    """Fit the y-limits to the given (filtered) signals, merging with what the axis already shows."""
    values = np.concatenate([np.asarray(s, dtype=float).ravel() for s in signals])
    values = values[np.isfinite(values)]
    if not len(values):
        return
    old = getattr(ax, "_fitted", None)
    if symmetric:
        top = max(float(np.max(np.abs(values))) * LIMIT_MARGIN, minimum)
        lo, hi = -top, top
    else:
        span = max(float(np.ptp(values)), minimum)
        lo, hi = float(np.min(values)) - 0.15 * span, float(np.max(values)) + 0.15 * span
    if old is not None:
        lo, hi = min(lo, old[0]), max(hi, old[1])
    ax._fitted = (lo, hi)
    ax.set_ylim(lo, hi)


def legend(ax, ncol: int = 3) -> None:
    """Legend in the title row, right-aligned, so it never covers the signal."""
    ax.legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=ncol, fontsize=8, frameon=False,
              borderaxespad=0.1, handlelength=1.5, columnspacing=1.0)


def style_axis(ax, title: str, ylabel: str) -> None:
    """Common look: title top-left (what the plot is), unit in the y label, light grid, zero line."""
    ax._fitted = None
    ax.set_title(title, loc="left", fontsize=9, color=COLOUR["caption"], pad=3)
    ax.set_ylabel(ylabel, fontsize=9)
    ax.axhline(0, color=COLOUR["zero"], linewidth=0.6, zorder=1)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)


def start_phases(annotations, t_end: float, push_end_s: float | None = None) -> list[tuple[str, float, float]]:
    """(name, start_s, end_s) of rest, rocking, push and glide, from the automatic landmarks.

    rest ... movement start ... rocking ... max extension ... push ... push_end_s ... glide.
    A phase whose boundaries are unknown is left out (nothing is guessed)."""
    def mark(name: str) -> float | None:
        times = [a.t_s for a in annotations if a.label == name]
        return times[0] if times else None

    t_move, t_ext = mark("movement start"), mark("max extension")
    phases = []
    if t_move is not None:
        phases.append(("rest", -1e9, t_move))
    if t_ext is not None:
        phases.append(("rocking", t_move if t_move is not None else -1e9, t_ext))
        if push_end_s is not None and push_end_s > t_ext:
            phases.append(("push", t_ext, push_end_s))
            phases.append(("glide", push_end_s, t_end))
        else:
            phases.append(("push", t_ext, t_end))
    return phases


def shade_phases(ax, phases) -> None:
    for name, a, b in phases:
        if PHASE_COLOUR[name] != "#ffffff":
            ax.axvspan(a, b, color=PHASE_COLOUR[name], linewidth=0, zorder=0)


def draw_phase_strip(ax, phases, t_range: tuple[float, float], landmark_s: float | None,
                     user_marks=()) -> None:
    """Thin strip above the plots: the phase names, the sync landmark and the user's markers."""
    ax.clear()
    ax.set_ylim(0, 1)
    ax.set_yticks([])
    ax.tick_params(bottom=False, labelbottom=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    t0, t1 = t_range
    for name, a, b in phases:
        a, b = max(a, t0), min(b, t1)
        if b <= a:
            continue
        ax.axvspan(a, b, color=PHASE_COLOUR[name] if name != "rest" else "#fafafa", linewidth=0)
        ax.text((a + b) / 2, 0.5, name, ha="center", va="center", fontsize=9, color=COLOUR["caption"],
                clip_on=True)
    if landmark_s is not None:
        ax.axvline(landmark_s, color=COLOUR["landmark"], linestyle="--", linewidth=1.1)
        ax.text(landmark_s, 1.05, "max extension (sync landmark)", ha="center", va="bottom", fontsize=8,
                color=COLOUR["landmark"], clip_on=False)
    # The user's markers below the strip, alternating left/right of their line so close ones stay legible.
    shown = [m for m in sorted(user_marks, key=lambda m: m.t_s)
             if landmark_s is None or abs(m.t_s - landmark_s) > 1e-3 or m.label != "max extension"]
    for k, mark in enumerate(shown):
        right = k % 2 == 1
        ax.text(mark.t_s, -0.05, (" " + mark.label) if right else (mark.label + " "), ha="left" if right else "right",
                va="top", fontsize=8, color=COLOUR["user_mark"], clip_on=False)


def draw_lines(axes, landmark_s: float | None, user_marks=()) -> None:
    """The sync landmark (dashed) and the user's markers (dotted) in every plot."""
    for ax in axes:
        if landmark_s is not None:
            ax.axvline(landmark_s, color=COLOUR["landmark"], linestyle="--", linewidth=1.0, zorder=2)
        for mark in user_marks:
            ax.axvline(mark.t_s, color=COLOUR["user_mark"], linestyle=":", linewidth=1.3, zorder=2)


def sync_badge(sync, track) -> tuple[str, str, str]:
    """(text, background, foreground) of the sync badge, the same in both tabs.

    One plain sentence: how the IMU time axis was moved, and how well the two sensors agree.
    t_video = t_imu + offset, so a negative offset means the IMU started recording first."""
    if sync is None:
        return "Sync: not done yet (IMU shown on its own clock)", "#e0e0e0", "black"
    off = sync.offset_s
    order = "IMU started first" if off < 0 else "video started first"
    shift = f"IMU time axis shifted by {off:+.3f} s ({order})"
    if sync.quality == "manual":
        return f"Sync MANUAL   {shift}   ({sync.note})", "#1565c0", "white"
    agree = ""
    if sync.check_corr is not None and sync.imu_forward and track is not None:
        try:
            from ..sync.xcorr import matched_window_s
            agree = (f"   video and IMU acceleration agree: r = {sync.check_corr:.3f} "
                     f"over {matched_window_s(track):.1f} s of rocking")
        except ValueError:
            agree = f"   r = {sync.check_corr:.3f}"
    if sync.quality == "good":
        return f"Sync GOOD   {shift}{agree}", "#2e7d32", "white"
    return f"Sync DOUBTFUL   {shift}{agree}   ({sync.note})", "#f9a825", "black"
