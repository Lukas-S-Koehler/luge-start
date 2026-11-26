"""Kinematics from a marker track, and random frame access for the player."""
import cv2
import numpy as np
import pytest

from lugestart.analysis.kinematics import agreement, kinematics, metres_per_px
from lugestart.models import MarkerTrack
from lugestart.vision.video import VideoReader, frame_index_at

FPS = 30.0


def _track(x_of_t, n=90, lost=(), size_px=100.0):
    t = np.arange(n) / FPS
    x = x_of_t(t).astype(float)
    y = np.full(n, 200.0)
    for k in lost:
        x[k] = y[k] = np.nan
    return MarkerTrack(t_s=t, x_px=x, y_px=y, fps=FPS, source="x.mp4",
                       size_px=np.where(np.isnan(x), np.nan, size_px), method=np.array([""] * n))


def test_constant_acceleration_is_recovered():
    # x = 50 + 0.5 * 40 * t^2  ->  v = 40 t, a = 40 px/s^2
    track = _track(lambda t: 50 + 20 * t ** 2)
    k = kinematics(track)
    mid = slice(10, -10)                     # ignore the filter's edge effects
    assert k.unit == "px" and k.m_per_px is None
    assert np.allclose(k.ax[mid], 40.0, atol=0.5)
    assert np.allclose(k.vx[mid], 40 * k.t_s[mid], atol=1.0)
    assert np.allclose(k.vy, 0.0, atol=1e-6)


def test_gaps_are_filled_and_noise_is_smoothed():
    rng = np.random.default_rng(1)
    clean = lambda t: 100 + 60 * t                     # 60 px/s
    track = _track(lambda t: clean(t) + rng.normal(0, 1.0, len(t)), lost=range(30, 36))
    k = kinematics(track)
    assert not np.isnan(k.x).any()
    # Noise of 1 px at 30 fps through a 7-frame fit leaves some ripple; the mean must stay close.
    assert np.abs(k.vx[10:-10] - 60.0).mean() < 10.0   # gap and noise do not wreck the velocity
    assert np.isnan(track.x_px[30])                    # the raw track is untouched


def test_metres_from_marker_size():
    track = _track(lambda t: 50 + 100 * t, size_px=100.0)
    assert metres_per_px(track, None) is None
    scale = metres_per_px(track, 150.0)                # 150 mm marker seen as 100 px
    assert scale == pytest.approx(0.0015)
    k = kinematics(track, 150.0)
    assert k.unit == "m" and np.allclose(k.vx[10:-10], 100 * 0.0015, atol=1e-3)


def test_too_few_detections_raise():
    track = _track(lambda t: t, lost=range(0, 80))
    with pytest.raises(ValueError, match="too few"):
        kinematics(track)


def test_agreement_is_one_for_same_shape_and_nan_without_overlap():
    t = np.linspace(0, 3, 300)
    s = np.sin(2 * np.pi * t)
    assert agreement(t, s, t + 0.0, 5 * s) == pytest.approx(1.0)
    assert agreement(t, s, t, -s) == pytest.approx(-1.0)
    assert np.isnan(agreement(t, s, t + 10, s))
    assert np.isnan(agreement(t, np.ones_like(t), t, s))


def test_frame_index_at_picks_nearest_and_clamps():
    t = np.arange(10) / FPS
    assert frame_index_at(t, -1.0) == 0
    assert frame_index_at(t, 99.0) == 9
    assert frame_index_at(t, 3.4 / FPS) == 3
    assert frame_index_at(t, 3.6 / FPS) == 4


def test_video_reader_random_access(tmp_path):
    path = str(tmp_path / "v.mp4")
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 30, (64, 48))
    for i in range(20):
        writer.write(np.full((48, 64, 3), i * 10, np.uint8))     # frame i has brightness 10 i
    writer.release()

    reader = VideoReader(path)
    assert reader.frame_count == 20 and reader.fps == pytest.approx(30, abs=0.5)
    level = lambda i: float(reader.frame(i).mean())               # noqa: E731
    assert level(0) == pytest.approx(0, abs=4)
    assert level(1) == pytest.approx(10, abs=4)                   # sequential read
    assert level(15) == pytest.approx(150, abs=4)                 # jump forward
    assert level(3) == pytest.approx(30, abs=4)                   # jump back
    assert level(500) == pytest.approx(190, abs=4)                # clamped to the last frame
    reader.close()


def test_video_reader_rejects_missing_file(tmp_path):
    with pytest.raises(ValueError, match="Cannot open"):
        VideoReader(str(tmp_path / "nope.mp4"))
