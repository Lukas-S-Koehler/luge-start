import dataclasses
"""Acceleration-correlation sync (sync/xcorr.py) on synthetic data built like
the official takes: the sled rocks, then pushes out of the frame (marker lost),
the IMU sees the forward acceleration on -y plus wheel vibration."""
import numpy as np
import pytest

from lugestart.models import ImuRecording, MarkerTrack
from lugestart.sync.xcorr import clean_segment, xcorr_sync

PX_PER_M = 400.0


def _x_m(t):
    """Two rocking cycles (period 2.8 s, growing), then the push."""
    rock = 0.25 * np.sin(2 * np.pi * t / 2.8) * np.clip(t / 6.0, 0, 1)
    push = np.where(t > 7.0, 3.0 * (t - 7.0) ** 2, 0.0)
    return rock + push


def _track(fps=30.0, seed=1, lose_after_s=7.6, false_hits=True):
    rng = np.random.default_rng(seed)
    t = np.arange(0, 12.0, 1 / fps)
    x = 640 + PX_PER_M * _x_m(t) + rng.normal(0, 1.0, len(t))
    y = np.full_like(x, 500.0)
    x[t > lose_after_s] = np.nan                    # sled leaves the frame
    y[t > lose_after_s] = np.nan
    if false_hits:                                  # a few wrong detections later on
        late = np.flatnonzero(t > 9.0)[:10]
        x[late], y[late] = 200.0, 150.0
    return MarkerTrack(t_s=t, x_px=x, y_px=y, fps=fps, source="synthetic")


def _imu(offset_true_s, axis=1, sign=-1, rate_hz=120.0, seed=2):
    """IMU clock starts offset_true_s before the video (t_video = t_imu + offset)."""
    rng = np.random.default_rng(seed)
    t_imu = np.arange(0, 14.0, 1 / rate_hz)
    t_vid = t_imu + offset_true_s
    dt = 1e-3
    a = (_x_m(t_vid + dt) - 2 * _x_m(t_vid) + _x_m(t_vid - dt)) / dt ** 2
    acc = rng.normal(0, 0.3, (len(t_imu), 3))
    acc += 1.5 * np.sin(2 * np.pi * 9.0 * t_imu)[:, None] * (np.abs(a) > 0.01)[:, None]   # wheel vibration
    acc[:, 2] += 9.81
    acc[:, axis] += sign * a
    gyr = rng.normal(0, 1.0, (len(t_imu), 3))
    return ImuRecording(t_s=t_imu, acc=acc, gyr=gyr, acc_unit="m/s^2", gyr_unit="deg/s", source="synthetic")


@pytest.mark.parametrize("offset", [-0.15, 0.4, -2.0])
def test_finds_offset_within_one_frame(offset):
    sync = xcorr_sync(_track(), _imu(offset), axis="y", sign=-1)
    assert sync.quality == "good"
    assert sync.offset_s == pytest.approx(offset, abs=1 / 30)


def test_auto_finds_axis_and_sign():
    sync = xcorr_sync(_track(), _imu(-0.15, axis=1, sign=-1), axis="auto")
    assert sync.offset_s == pytest.approx(-0.15, abs=1 / 30)
    assert "-acc_y" in sync.note


def test_clean_segment_ignores_false_hits():
    track = _track()
    first, last = clean_segment(track)
    assert track.t_s[last] <= 7.6
    assert track.t_s[first] == 0.0


def test_too_little_tracking_raises():
    with pytest.raises(ValueError):
        xcorr_sync(_track(lose_after_s=1.0, false_hits=False), _imu(0.0), axis="y", sign=-1)


def test_reports_forward_axis():
    sync = xcorr_sync(_track(), _imu(-0.15, axis=1, sign=-1), axis="auto")
    assert sync.imu_forward == "-y"


def test_sled_frame_turns_minus_y_into_x():
    from lugestart.imu.processing import sled_rotation, to_sled_frame
    imu = _imu(0.0, axis=1, sign=-1)
    sled = to_sled_frame(imu, sled_rotation("-y"))
    assert np.allclose(sled.acc[:, 0], -imu.acc[:, 1])     # forward
    assert np.allclose(sled.acc[:, 2], imu.acc[:, 2])      # gravity axis unchanged
    assert np.allclose(sled.gyr[:, 1], imu.gyr[:, 0])      # pitch rate: about sensor x
    r = sled_rotation("-y")
    assert np.allclose(r @ r.T, np.eye(3)) and np.isclose(np.linalg.det(r), 1.0)   # a real rotation
    # after the rotation the correlation sees forward on +x
    assert xcorr_sync(_track(), to_sled_frame(_imu(-0.15, axis=1, sign=-1), r), axis="auto").imu_forward == "+x"


def test_max_extension_is_last_turn_before_the_push():
    from lugestart.sync.xcorr import max_extension_s
    t_ext = max_extension_s(_track())
    # x(t) peaks every 2.8 s (first at 0.7 s, growing amplitude); the last peak before the push at 7 s
    assert t_ext == pytest.approx(0.7 + 2 * 2.8, abs=0.15)


def test_forward_axis_follows_direction_of_travel():
    from lugestart.sync.xcorr import forward_axis
    from lugestart.models import Event, SyncResult
    base = SyncResult(offset_s=0.0, video_event=Event(0, "v"), imu_event=Event(0, "i"), imu_forward="-y")
    assert forward_axis(base) == "-y"                                   # travel to larger image x
    assert forward_axis(dataclasses.replace(base, forward_sign=-1)) == "+y"   # travel to smaller x


def test_sled_frame_xy_flips_to_travel_and_up():
    from lugestart.analysis.kinematics import sled_frame_xy
    t = np.arange(5) / 30.0
    track = MarkerTrack(t_s=t, x_px=np.array([np.nan, 500, 480, 450, 400.0]),
                        y_px=np.array([np.nan, 300, 290, 300, 310.0]), fps=30.0, source="")
    x, y = sled_frame_xy(track, forward_sign=-1)
    assert np.isnan(x[0]) and x[1] == 0 and x[4] == 100      # moving left = travelling forward
    assert y[2] == 10                                        # image y up by 10 px = +10 up
