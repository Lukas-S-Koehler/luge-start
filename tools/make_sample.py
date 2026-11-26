"""Build the committed synthetic sample bundle: python tools/make_sample.py

Why synthetic: our real takes show people's faces, so they stay out of the repo (CLAUDE.md rule 10).
This makes a tiny, fully reproducible start-like recording (about 1 MB) that anyone can open with
no sensor and no camera: an ArUco marker (ID 42) moves like a luge start (hold still, back,
forward, back to the maximum extension, push, hold still), and a matching Xsens-style IMU file is
derived from the same motion. The IMU clock is deliberately offset by IMU_LEAD_S so the sync has
something to find. The bundle is written with the app's own tracker and sync code.

Ground truth: the maximum extension is at t = 4.3 s in the video, so a correct sync gives an
IMU shift of about -IMU_LEAD_S.
"""
from __future__ import annotations

import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from lugestart.io.bundle import save_bundle                                    # noqa: E402
from lugestart.io.imu_csv import load_imu                                       # noqa: E402
from lugestart.models import Annotation, Recording                              # noqa: E402
from lugestart.sync.estimate import check_sync, estimate_offset, shift_imu      # noqa: E402
from lugestart.sync.events import find_event_imu, find_event_video              # noqa: E402
from lugestart.vision.tracker import DEFAULT_MARKER_ID, track_marker            # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "samples", "synthetic_start")
W, H, FPS, DURATION_S = 640, 360, 30.0, 9.0
IMU_HZ, IMU_LEAD_S = 120.0, 0.40       # IMU clock = video clock + IMU_LEAD_S
MARKER_PX, MARKER_MM = 80, 150.0       # black square size in the image, printed side length
G = 9.81

# (time_s, x_px) waypoints: still, back, forward, back to the maximum extension (4.3 s), push, still
WAYPOINTS = [(0.0, 380), (1.5, 380), (2.5, 230), (3.3, 330), (4.3, 130), (6.0, 520), (9.0, 520)]


def x_of_t(t_s: np.ndarray) -> np.ndarray:
    """Cosine-eased motion through the waypoints (zero speed at every waypoint)."""
    times, xs = zip(*WAYPOINTS)
    out = np.empty_like(t_s)
    for i, t in enumerate(t_s):
        k = min(max(np.searchsorted(times, t, side="right") - 1, 0), len(times) - 2)
        u = np.clip((t - times[k]) / (times[k + 1] - times[k]), 0.0, 1.0)
        out[i] = xs[k] + (xs[k + 1] - xs[k]) * (1 - np.cos(np.pi * u)) / 2
    return out


def write_video(path: str) -> None:
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250)
    marker = cv2.aruco.generateImageMarker(dictionary, DEFAULT_MARKER_ID, MARKER_PX)
    marker = cv2.copyMakeBorder(marker, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)  # quiet zone
    mh, mw = marker.shape
    t = np.arange(int(DURATION_S * FPS)) / FPS
    x = x_of_t(t)
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for xi in x:
        frame = np.full((H, W, 3), 128, np.uint8)
        cv2.line(frame, (0, 270), (W, 270), (90, 90, 90), 2)         # floor line, gives the scene a horizon
        x0, y0 = int(xi - mw / 2), int(180 - mh / 2)
        frame[y0:y0 + mh, x0:x0 + mw] = cv2.cvtColor(marker, cv2.COLOR_GRAY2BGR)
        writer.write(frame)
    writer.release()


def write_imu(path: str) -> None:
    """Xsens DOT style CSV (SDK layout) from the same motion, in the IMU's own clock."""
    rng = np.random.default_rng(42)
    tau = np.arange(int((DURATION_S + IMU_LEAD_S) * IMU_HZ)) / IMU_HZ      # IMU clock
    t = tau - IMU_LEAD_S                                                    # same instants, video clock
    dt = 1.0 / IMU_HZ
    m_per_px = (MARKER_MM / 1000.0) / MARKER_PX
    x_m = x_of_t(np.clip(t, 0, DURATION_S)) * m_per_px
    v_x = np.gradient(x_m, dt)                                              # m/s
    a_x = np.gradient(v_x, dt)                                              # m/s^2 along the movement
    acc = np.column_stack([a_x, np.zeros_like(a_x), np.full_like(a_x, G)]) + rng.normal(0, 0.03, (len(tau), 3))
    gyr = np.column_stack([np.zeros_like(a_x), 40.0 * v_x, np.zeros_like(a_x)]) + rng.normal(0, 0.3, (len(tau), 3))
    ticks_us = (10_000_000 + tau * 1e6).astype(np.int64)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("SampleTimeFine,Acc_X,Acc_Y,Acc_Z,Gyr_X,Gyr_Y,Gyr_Z,Euler_X,Euler_Y,Euler_Z,Status\n")
        for k in range(len(tau)):
            f.write(f"{ticks_us[k]},{acc[k,0]:.4f},{acc[k,1]:.4f},{acc[k,2]:.4f},"
                    f"{gyr[k,0]:.4f},{gyr[k,1]:.4f},{gyr[k,2]:.4f},0.0000,0.0000,0.0000,0\n")


def main() -> None:
    raw = os.path.join(OUT, "_raw")
    os.makedirs(raw, exist_ok=True)
    video, imu_csv = os.path.join(raw, "video.mp4"), os.path.join(raw, "imu.csv")
    write_video(video)
    write_imu(imu_csv)

    track = track_marker(video)
    imu = load_imu(imu_csv)
    video_event = find_event_video(track)
    try:
        imu_event = find_event_imu(imu, axis="x")
    except ValueError:
        imu_event = find_event_imu(imu, axis="x", mirror=True)
    sync = check_sync(estimate_offset(video_event, imu_event), track, imu)
    shift_imu(imu, sync)
    rec = Recording(
        name="synthetic_start", video_path=video, imu_path=imu_csv, imu=imu, track=track, sync=sync,
        annotations=[Annotation(1.5, "start of pull-back"), Annotation(4.3, "max extension"),
                     Annotation(4.4, "1st push")],
        meta={"marker_size_mm": MARKER_MM, "operator": "generated by tools/make_sample.py",
              "notes": "Synthetic data, no real athlete. Ground truth: max extension at 4.3 s in the video, "
                       f"IMU clock = video clock + {IMU_LEAD_S} s."})
    save_bundle(rec, OUT)
    for f in (video, imu_csv):
        os.remove(f)
    os.rmdir(raw)
    print(f"track found {np.mean(~np.isnan(track.x_px)):.0%}; video event {video_event.t_s:.2f} s, "
          f"IMU event {imu_event.t_s:.2f} s, offset {sync.offset_s:+.2f} s (expected {-IMU_LEAD_S:+.2f}), "
          f"quality {sync.quality}")


if __name__ == "__main__":
    main()
