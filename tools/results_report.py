"""Result figures for the report and the video: how well the sync works on all takes.

    python tools/results_report.py data/ --out docs/results

Every sub-folder of data/ that holds a recording (<name>.mp4, <name>.mp4.times.csv,
<name>_imu.csv) is tracked, synchronised by acceleration correlation and analysed.
Tracking takes about real time per video; results are cached in <out>/cache.pkl.
The figures show plots only (no video frames), so they can be shared.

Figures:
  sync_all_takes.png    video vs IMU acceleration after the shift, one panel per take
  sync_summary.png      offset and correlation per take
  correlation_curve.png correlation against time shift for one take (one clear peak)
  pitch_filter.png      why alpha needs a long filter time constant (M1)
  tracking_coverage.png where the marker was found or lost, per take
  summary.csv           one row per take
"""
from __future__ import annotations

import argparse
import csv
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib                                     # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
from scipy.integrate import cumulative_trapezoid      # noqa: E402

from lugestart.imu.processing import pitch_deg, sled_rotation, to_sled_frame   # noqa: E402
from lugestart.io.imu_csv import load_imu             # noqa: E402
from lugestart.sync.xcorr import (_correlation_curve, imu_acceleration,       # noqa: E402
                                  max_extension_s, video_acceleration, xcorr_sync)
from lugestart.vision.tracker import track_marker     # noqa: E402

VIDEO_C, IMU_C, GREY = "#1f5fa8", "#c4572a", "#8a8a8a"
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "font.size": 9})


def find_recordings(root: str) -> list[tuple[str, str, str]]:
    found = []
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        video, imu = os.path.join(d, f"{name}.mp4"), os.path.join(d, f"{name}_imu.csv")
        if os.path.isfile(video) and os.path.isfile(imu):
            found.append((name, video, imu))
    return found


def load_all(root: str, cache_path: str) -> dict:
    cache = pickle.load(open(cache_path, "rb")) if os.path.isfile(cache_path) else {}
    for name, video, imu_path in find_recordings(root):
        if name not in cache:
            print(f"tracking {name} ...", flush=True)
            cache[name] = (load_imu(imu_path), track_marker(video))
    pickle.dump(cache, open(cache_path, "wb"))
    return cache


def short(name: str) -> str:
    return name.replace("official_", "#")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("data", help="folder with one sub-folder per recording")
    ap.add_argument("--out", default="results")
    ap.add_argument("--example", default="official_15", help="take used for the single-take figures")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    takes = load_all(args.data, os.path.join(args.out, "cache.pkl"))
    if not takes:
        sys.exit(f"no recordings found in {args.data}")
    names = sorted(takes, key=lambda n: int(n.split("_")[-1]) if n.split("_")[-1].isdigit() else 0)

    rows, syncs = [], {}
    for n in names:
        imu, track = takes[n]
        s = xcorr_sync(track, imu)
        syncs[n] = s
        rows.append({"take": n, "quality": s.quality, "offset_s": round(s.offset_s, 3),
                     "correlation": round(s.check_corr, 3), "margin": round(s.check_margin, 3),
                     "imu_forward": s.imu_forward, "marker_found_pct": round(100 * track.found.mean(), 1),
                     "max_extension_s": round(max_extension_s(track) or float("nan"), 2)})
    with open(os.path.join(args.out, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # 1. every take: video acceleration vs shifted IMU acceleration (z-scored: shapes, not units)
    cols = 2
    fig, axs = plt.subplots(int(np.ceil(len(names) / cols)), cols, figsize=(11, 1.9 * np.ceil(len(names) / cols)),
                            sharex=False, squeeze=False)
    for ax, n in zip(axs.ravel(), names):
        imu, track = takes[n]
        s = syncs[n]
        tv, av = video_acceleration(track)
        axis, sign = s.imu_forward[-1], (-1 if s.imu_forward.startswith("-") else 1)
        tg, ag = imu_acceleration(imu, axis, sign)
        ax.plot(tv, (av - av.mean()) / av.std(), color=VIDEO_C, lw=1.6, label="video (marker x, d²/dt²)")
        ax.plot(tg + s.offset_s, (ag - ag.mean()) / ag.std(), color=IMU_C, lw=1.2, label=f"IMU ({s.imu_forward} axis)")
        ax.set_xlim(tv[0] - 0.5, tv[-1] + 0.5)
        ax.set_title(f"{short(n)}   shift {s.offset_s * 1000:+.0f} ms   r = {s.check_corr:.2f}", fontsize=9, loc="left")
        ax.set_yticks([])
    for ax in axs.ravel()[len(names):]:
        ax.axis("off")
    axs[0, 0].legend(loc="upper left", fontsize=8, frameon=False)
    for ax in axs[-1]:
        ax.set_xlabel("time on the video clock [s]")
    fig.suptitle("Synchronisation on every take: sled acceleration from the video and from the IMU after the time shift "
                 "(both low-passed at 2 Hz, normalised)", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(os.path.join(args.out, "sync_all_takes.png"), dpi=150)
    plt.close(fig)

    # 2. summary: offset and correlation per take (two charts, no shared axis)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.2))
    y = np.arange(len(names))[::-1]
    a1.scatter([syncs[n].offset_s * 1000 for n in names], y, s=40, color=VIDEO_C, zorder=3)
    a1.axvline(0, color=GREY, lw=0.8)
    a1.axvspan(-1000 / 30, 1000 / 30, color=GREY, alpha=0.12, lw=0, label="± 1 video frame")
    a1.set_yticks(y, [short(n) for n in names])
    a1.set_xlabel("time shift IMU -> video [ms]")
    a1.set_title("Offset found", loc="left")
    a1.legend(frameon=False, fontsize=8, loc="lower right")
    a2.scatter([syncs[n].check_corr for n in names], y, s=40, color=VIDEO_C, zorder=3)
    a2.axvline(0.6, color=GREY, lw=0.8, ls="--")
    a2.text(0.605, y[-1] - 0.4, "GOOD above 0.6", fontsize=8, color="#555")
    a2.set_xlim(0.5, 1.01)
    a2.set_yticks(y, [short(n) for n in names])
    a2.set_xlabel("correlation r at the best shift")
    a2.set_title("How alike the two signals are", loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(args.out, "sync_summary.png"), dpi=150)
    plt.close(fig)

    ex = args.example if args.example in takes else names[0]
    imu, track = takes[ex]
    s = syncs[ex]

    # 3. correlation against shift for one take
    tv, av = video_acceleration(track)
    tg, ag = imu_acceleration(imu, s.imu_forward[-1], -1 if s.imu_forward.startswith("-") else 1)
    lags, corr = _correlation_curve(tv, av, tg, ag)
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.plot(-lags, corr, color=VIDEO_C, lw=2)
    ax.axvline(s.offset_s, color=IMU_C, lw=1.2, ls="--")
    ax.annotate(f"best shift {s.offset_s * 1000:+.0f} ms, r = {s.check_corr:.2f}", (s.offset_s, s.check_corr),
                xytext=(12, -14), textcoords="offset points", fontsize=9)
    ax.set_xlabel("time shift applied to the IMU [s]")
    ax.set_ylabel("correlation r")
    ax.set_title(f"{short(ex)}: every possible shift tried; the rocking repeats, so there are side peaks, "
                 "but one clear maximum", loc="left", fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(args.out, "correlation_curve.png"), dpi=150)
    plt.close(fig)

    # 4. pitch filter: accelerometer-dominated vs gyro-dominated alpha
    sled = to_sled_frame(imu, sled_rotation(s.imu_forward))
    t = sled.t_s + s.offset_s
    w = sled.gyr[:, 1] - np.median(sled.gyr[sled.t_s <= 1.0, 1])
    gyro_only = np.median(pitch_deg(sled)[:120]) + cumulative_trapezoid(w, sled.t_s, initial=0)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
    a1.plot(t, pitch_deg(sled, tau_s=1.0), color=GREY, lw=1.2, label="filter time constant 1 s (before)")
    a1.plot(t, pitch_deg(sled), color=VIDEO_C, lw=1.8, label="5 s + gyro bias removed (now)")
    a1.plot(t, gyro_only, color=IMU_C, lw=1.0, ls="--", label="gyroscope only (reference)")
    a1.set_ylabel("alpha [deg]")
    a1.legend(frameon=False, fontsize=8, loc="lower left")
    a1.set_title(f"{short(ex)}: the old alpha followed the sled's acceleration, not its tilt", loc="left", fontsize=9)
    tg, ag = imu_acceleration(sled, "x", 1)
    a2.plot(tg + s.offset_s, ag, color=GREY, lw=1.4)
    a2.set_ylabel("acceleration along\nthe sled [m/s²]")
    a2.set_xlabel("time on the video clock [s]")
    fig.tight_layout()
    fig.savefig(os.path.join(args.out, "pitch_filter.png"), dpi=150)
    plt.close(fig)

    # 5. tracking coverage
    fig, ax = plt.subplots(figsize=(9, 0.38 * len(names) + 1))
    for k, n in enumerate(names):
        _, tr = takes[n]
        yk = len(names) - 1 - k
        ax.scatter(tr.t_s[tr.found], np.full(tr.found.sum(), yk), marker="|", s=60, color=VIDEO_C, lw=1)
        ax.scatter(tr.t_s[~tr.found], np.full((~tr.found).sum(), yk), marker="|", s=60, color="#d9d9d9", lw=1)
        te = max_extension_s(tr)
        if te is not None:
            ax.scatter([te], [yk], marker="v", s=40, color=IMU_C, zorder=3)
    ax.set_yticks(range(len(names)), [short(n) for n in names[::-1]])
    ax.set_xlabel("time on the video clock [s]")
    ax.set_title("Marker found (blue) or lost (grey) per frame; triangle = max extension. "
                 "It is lost in the fast push (motion blur) and when the sled has left.", loc="left", fontsize=9)
    ax.grid(False)
    fig.tight_layout()
    fig.savefig(os.path.join(args.out, "tracking_coverage.png"), dpi=150)
    plt.close(fig)

    for r in rows:
        print(r)
    print(f"figures written to {args.out}")


if __name__ == "__main__":
    main()
