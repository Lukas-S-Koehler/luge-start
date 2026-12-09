"""Derived IMU signals for M1: pitch angle alpha, angular rate omega, linear acceleration.

All maths in the x-z plane of the sensor (rotation about the sensor y axis).
Raw data is never modified; these functions return new arrays.

Convention (derived, see docs/decisions.md): with the sensor tilted by angle
theta about its y axis, a resting sensor reads
    acc_x = -g * sin(theta),  acc_z = g * cos(theta)
so theta = atan2(-acc_x, acc_z), and the gyro rate about y is d(theta)/dt.
[CONFIRM] the sign of the axes against the Xsens manual / a real tilt test.
"""
from __future__ import annotations

import dataclasses

import numpy as np
from scipy.signal import butter, filtfilt

from ..models import ImuRecording

G_MS2 = 9.81  # standard gravity; only used to gate the accelerometer


def lowpass(x: np.ndarray, t_s: np.ndarray, cutoff_hz: float, order: int = 4) -> np.ndarray:
    """Zero-phase Butterworth low-pass.

    Why zero-phase: a causal filter delays the signal, which would shift events
    and break the synchronisation. Works column-wise for (N, k) arrays.
    """
    fs_hz = (len(t_s) - 1) / (t_s[-1] - t_s[0])
    if cutoff_hz >= fs_hz / 2:
        raise ValueError(f"cutoff {cutoff_hz} Hz must be below Nyquist {fs_hz / 2:.1f} Hz")
    b, a = butter(order, cutoff_hz / (fs_hz / 2))
    return filtfilt(b, a, x, axis=0)


def pitch_deg(rec: ImuRecording, tau_s: float = 1.0) -> np.ndarray:
    """Pitch angle alpha (deg) in the x-z plane, complementary filter.

    The gyro (rate about y) is smooth but drifts; the accelerometer tilt is
    drift-free but wrong while the sensor accelerates. Blend: trust the gyro
    on short times, the accelerometer on times longer than tau_s. The
    accelerometer is ignored when |acc_xz| differs a lot from g (the sensor
    is accelerating, so it does not measure the vertical).
    """
    t_s = rec.t_s
    ax, az, wy = rec.acc[:, 0], rec.acc[:, 2], np.deg2rad(rec.gyr[:, 1])
    theta_acc = np.arctan2(-ax, az)
    mag_ok = np.abs(np.hypot(ax, az) - G_MS2) < 0.15 * G_MS2

    theta = np.empty(len(t_s))
    theta[0] = theta_acc[0]
    for k in range(1, len(t_s)):
        dt = t_s[k] - t_s[k - 1]
        pred = theta[k - 1] + wy[k] * dt
        if mag_ok[k]:
            w = dt / (tau_s + dt)  # weight of the accelerometer
            err = (theta_acc[k] - pred + np.pi) % (2 * np.pi) - np.pi  # wrap to +-pi
            pred += w * err
        theta[k] = pred
    return np.rad2deg(theta)


def linear_acc_xz(rec: ImuRecording, pitch: np.ndarray) -> np.ndarray:
    """Acceleration in the sensor x-z plane with gravity removed, (M, 2) in m/s^2.

    Column 0 is x, column 1 is z (sensor frame). Gravity in the sensor frame
    is (-g sin(theta), g cos(theta)); subtract it from the reading.
    """
    theta = np.deg2rad(pitch)
    gravity = G_MS2 * np.column_stack([-np.sin(theta), np.cos(theta)])
    return rec.acc[:, [0, 2]] - gravity


# ---- sled frame ---------------------------------------------------------
# The M1 maths above assumes sensor x = forward and pitch about sensor y. On the
# official set-up the sensor is mounted with -y forward (docs/decisions.md,
# 2026-12-09), so the IMU is first rotated into the sled frame:
#   x' = forward, z' = z (up, carries gravity), y' = z' x x' (lateral),
# which keeps a right-handed frame. Both acc and gyr rotate the same way.

AXIS_UNIT = {"x": np.array([1.0, 0, 0]), "y": np.array([0, 1.0, 0])}


def sled_rotation(forward: str) -> np.ndarray:
    """3x3 matrix R with sled = R @ sensor, for forward like "+x", "-y"."""
    sign = -1.0 if forward.startswith("-") else 1.0
    f = sign * AXIS_UNIT[forward.lstrip("+-")]
    z = np.array([0, 0, 1.0])
    return np.vstack([f, np.cross(z, f), z])


def to_sled_frame(rec: ImuRecording, rotation: np.ndarray) -> ImuRecording:
    """Copy of rec with acc and gyr expressed in the sled frame (time unchanged)."""
    rotation = np.asarray(rotation, dtype=float)
    return dataclasses.replace(rec, acc=rec.acc @ rotation.T, gyr=rec.gyr @ rotation.T)
