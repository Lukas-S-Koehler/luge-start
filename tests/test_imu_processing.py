"""Tests for lugestart.imu.processing on synthetic rotations (known answer)."""
import dataclasses
import numpy as np
import pytest

from lugestart.imu.processing import G_MS2, linear_acc_xz, lowpass, pitch_deg
from lugestart.models import ImuRecording

FS = 120.0


def _rec(theta_rad: np.ndarray, extra_acc_xz=None, gyro_bias_dps=0.0) -> ImuRecording:
    """Sensor tilting by theta about y, ideal readings (+ optional bias/accel)."""
    t = np.arange(len(theta_rad)) / FS
    acc = np.column_stack([-G_MS2 * np.sin(theta_rad), np.zeros_like(t), G_MS2 * np.cos(theta_rad)])
    if extra_acc_xz is not None:
        acc[:, 0] += extra_acc_xz[:, 0]
        acc[:, 2] += extra_acc_xz[:, 1]
    wy = np.rad2deg(np.gradient(theta_rad, t)) + gyro_bias_dps
    gyr = np.column_stack([np.zeros_like(t), wy, np.zeros_like(t)])
    return ImuRecording(t, acc, gyr, "m/s^2", "deg/s", "synthetic")


def test_pitch_follows_a_slow_tilt():
    t = np.arange(0, 6, 1 / FS)
    theta = np.deg2rad(30) * np.sin(2 * np.pi * 0.25 * t)
    est = pitch_deg(_rec(theta))
    assert np.max(np.abs(est - np.rad2deg(theta))) < 1.0


def test_gyro_bias_does_not_make_pitch_drift():
    theta = np.zeros(int(20 * FS))  # sensor lies still for 20 s, gyro biased 2 deg/s
    est = pitch_deg(_rec(theta, gyro_bias_dps=2.0))
    assert abs(est[-1]) < 3.0  # pure integration would give 40 deg


def test_linear_acc_is_zero_at_rest_and_recovers_a_push():
    n = int(4 * FS)
    theta = np.full(n, np.deg2rad(20))
    push = np.zeros((n, 2))
    push[200:240, 0] = 3.0  # 3 m/s^2 along x for a third of a second
    rec = _rec(theta, extra_acc_xz=push)
    lin = linear_acc_xz(rec, np.rad2deg(theta))  # true pitch given
    assert np.allclose(lin[:150], 0, atol=1e-9)
    assert np.allclose(lin[210:230, 0], 3.0, atol=1e-9)


def test_lowpass_removes_noise_without_shifting_the_peak():
    t = np.arange(0, 4, 1 / FS)
    clean = np.exp(-((t - 2) ** 2) / 0.05)
    noisy = clean + 0.2 * np.sin(2 * np.pi * 50 * t)
    out = lowpass(noisy, t, cutoff_hz=8)
    assert np.argmax(out) == pytest.approx(np.argmax(clean), abs=1)


def test_lowpass_rejects_cutoff_above_nyquist():
    t = np.arange(0, 1, 1 / FS)
    with pytest.raises(ValueError):
        lowpass(np.zeros_like(t), t, cutoff_hz=70)


def test_measured_gravity_removes_sensor_scale_error():
    # A sensor that reads 5 % high: a_z must still be zero at rest.
    theta = np.full(1200, np.deg2rad(-12.0))
    rec = _rec(theta)
    rec = dataclasses.replace(rec, acc=rec.acc * 1.053)
    lin = linear_acc_xz(rec, np.rad2deg(theta))
    assert np.abs(lin).max() < 0.02
