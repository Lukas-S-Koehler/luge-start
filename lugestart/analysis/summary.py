"""Key numbers of one start, for the coach (Analysis tab, "Start summary").

Everything comes from signals the app already has; nothing is guessed:
  video  (marker x on the video clock): movement start, max extension, rocking
         cycles before it, pull-back distance, peak marker speed (frames where the
         marker was seen only)
  IMU    (sled frame, synchronised): peak acceleration of the push and the speed it
         adds. The camera loses the marker in the push (motion blur), the IMU does
         not, so the push is measured by the IMU. The speed gain integrates the
         acceleration over the push only (at most PUSH_WINDOW_S), where drift is small.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.integrate import trapezoid

from ..imu.processing import lowpass
from ..models import Annotation, ImuRecording, MarkerTrack

PUSH_WINDOW_S = 1.5      # the push is searched this long after max extension
ACC_LOWPASS_HZ = 3.0     # same trend filter as the plots


@dataclass
class StartSummary:
    rows: list[tuple[str, str]]       # (name, value with unit), in display order

    def text(self) -> str:
        width = max((len(n) for n, _ in self.rows), default=0)
        return "\n".join(f"{n:<{width}}  {v}" for n, v in self.rows)


def _mark(annotations: list[Annotation], name: str) -> float | None:
    times = [a.t_s for a in annotations if a.label == name]
    return times[0] if times else None


def start_summary(track: MarkerTrack | None, imu_synced: ImuRecording | None,
                  annotations: list[Annotation], m_per_px: float | None = None) -> StartSummary:
    rows: list[tuple[str, str]] = []
    t_start, t_ext = _mark(annotations, "movement start"), _mark(annotations, "max extension")
    unit, scale = ("m", m_per_px) if m_per_px else ("px", 1.0)

    if t_start is not None:
        rows.append(("movement start", f"{t_start:.2f} s"))
    if t_ext is not None:
        rows.append(("max extension", f"{t_ext:.2f} s"))
    if t_start is not None and t_ext is not None:
        rows.append(("rocking phase", f"{t_ext - t_start:.2f} s"))

    if track is not None and track.found.any():
        ok = track.found
        x0 = float(np.median(track.x_px[ok][:15]))                   # rest position
        if t_ext is not None:
            i = int(np.argmin(np.abs(track.t_s - t_ext)))
            if ok[i]:
                rows.append(("pull-back at max extension", f"{abs(track.x_px[i] - x0) * scale:.3g} {unit}"))
            before = ok & (track.t_s <= t_ext) & (track.t_s >= (t_start or 0.0))
            if before.sum() > 10:
                xs = track.x_px[before]
                turns = np.sum(np.diff(np.sign(np.diff(xs[::3]))) != 0)
                rows.append(("rocking turns before the push", f"{int(turns)}"))
        dt = np.diff(track.t_s)
        both = ok[1:] & ok[:-1]
        if both.any():
            v = np.abs(np.diff(track.x_px))[both] / dt[both]
            rows.append(("peak marker speed (seen frames)", f"{np.percentile(v, 99) * scale:.3g} {unit}/s"))

    push = push_phase(imu_synced, t_ext) if imu_synced is not None and t_ext is not None else None
    if push is not None:
        rows.append(("push: peak acceleration (IMU)", f"{push.peak_acc_ms2:.2f} m/s^2 at {push.peak_s:.2f} s"))
        rows.append(("push: speed gained (IMU)", f"{push.speed_gain_ms:.2f} m/s in {push.end_s - push.begin_s:.2f} s"))
    return StartSummary(rows)


@dataclass
class PushPhase:
    """The final push as the IMU sees it (video clock, sled frame)."""
    begin_s: float
    end_s: float
    peak_s: float
    peak_acc_ms2: float
    speed_gain_ms: float


def forward_acc_ms2(imu_synced: ImuRecording) -> np.ndarray:
    """IMU acceleration along the direction of travel, low-passed, offset at rest removed (m/s^2)."""
    t = imu_synced.t_s
    a = lowpass(imu_synced.acc[:, 0].astype(float), t, ACC_LOWPASS_HZ)
    return a - float(np.median(a[: max(5, int(np.searchsorted(t, t[0] + 1.0)))]))


def push_phase(imu_synced: ImuRecording, t_ext: float) -> PushPhase | None:
    """The push: the largest acceleration within PUSH_WINDOW_S after max extension, extended both
    ways while the acceleration keeps its sign. The speed gain integrates it over that span only,
    where drift is small. None if the IMU does not cover the window."""
    t, a = imu_synced.t_s, forward_acc_ms2(imu_synced)
    push = (t >= t_ext) & (t <= t_ext + PUSH_WINDOW_S)
    if push.sum() <= 5:
        return None
    seg_t, seg_a = t[push], a[push]
    k = int(np.argmax(np.abs(seg_a)))
    sign = np.sign(seg_a[k])
    same = sign * seg_a > 0                                   # the push phase: one direction
    end = np.argmax(~same[k:]) + k if (~same[k:]).any() else len(seg_a)
    begin = k - (np.argmax(~same[:k + 1][::-1]) if (~same[:k + 1]).any() else k)
    dv = abs(trapezoid(seg_a[begin:end], seg_t[begin:end]))
    return PushPhase(float(seg_t[begin]), float(seg_t[end - 1]), float(seg_t[k]), float(abs(seg_a[k])), float(dv))
