"""Comparison of two takes: alignment on the sync landmark, signal catalogue, units."""
import numpy as np
import pytest

from lugestart.analysis.compare import aligned, comparable, get_signal, make_take, signal_names
from lugestart.models import Event, ImuRecording, MarkerTrack, SyncResult

FPS = 30.0


def _track(n=90, size_px=100.0):
    t = np.arange(n) / FPS
    x = 100 + 50 * t
    return MarkerTrack(t_s=t, x_px=x, y_px=np.full(n, 200.0), fps=FPS, source="v.mp4",
                       size_px=np.full(n, size_px), method=np.array([""] * n))


def _imu(m=360):
    t = np.arange(m) / 120.0
    acc = np.zeros((m, 3))
    acc[:, 2] = 9.81
    return ImuRecording(t_s=t, acc=acc, gyr=np.zeros((m, 3)), acc_unit="m/s^2", gyr_unit="deg/s", source="i.csv")


def _sync(offset, video_t):
    return SyncResult(offset_s=offset, video_event=Event(video_t, "v"), imu_event=Event(video_t - offset, "i"))


def test_landmark_becomes_time_zero_in_both_takes():
    a = make_take("A", _track(), _imu(), _sync(0.5, 1.0))
    b = make_take("B", _track(), _imu(), _sync(0.2, 2.0))
    ta, _, _ = aligned(a, "marker speed", use_landmark=True)
    tb, _, _ = aligned(b, "marker speed", use_landmark=True)
    assert ta[30] == pytest.approx(0.0) and tb[60] == pytest.approx(0.0)    # frames at 1.0 s and 2.0 s


def test_imu_signals_use_the_shifted_clock():
    take = make_take("A", _track(), _imu(), _sync(0.5, 1.0))
    t, y, unit = get_signal(take, "IMU pitch rate (gyro y)")
    assert t[0] == pytest.approx(0.5) and unit == "deg/s"
    assert get_signal(take, "IMU acc x (gravity removed)")[2] == "m/s^2"


def test_without_sync_first_frame_is_reference():
    take = make_take("A", _track(), _imu(), None)
    assert not take.synced
    t, _, _ = aligned(take, "marker x", use_landmark=False)
    assert t[0] == 0.0


def test_catalogue_follows_available_data():
    assert signal_names(make_take("A", _track(), None, None)) == ["marker x", "marker speed", "marker acceleration x"]
    assert all(n.startswith("IMU") for n in signal_names(make_take("A", None, _imu(), None)))


def test_missing_data_raises_readable_error():
    take = make_take("A", None, _imu(), None)
    with pytest.raises(ValueError, match="marker data missing"):
        get_signal(take, "marker x")


def test_units_pixels_vs_metres_not_comparable():
    px = make_take("A", _track(), None, None)
    m = make_take("B", _track(), None, None, marker_size_mm=150)
    assert not comparable(get_signal(px, "marker x")[2], get_signal(m, "marker x")[2])
    assert comparable(get_signal(m, "marker speed")[2], "m/s")
