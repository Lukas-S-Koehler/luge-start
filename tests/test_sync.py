"""Events and sync on synthetic data built like the lecturers' demo
(reference/luge-start-sync-demo.html): x(t) falls to a minimum at 4.9 s, then
the final push."""
import numpy as np
import pytest

from lugestart.sync.events import find_event_imu, find_event_video
from lugestart.models import ImuRecording, MarkerTrack
from lugestart.sync.estimate import estimate_offset, manual_sync, shift_imu

KEY_T = [0.0, 1.0, 2.0, 3.0, 4.1, 4.9, 6.2, 8.0]
KEY_X = [0.18, 0.14, 0.20, 0.12, 0.24, 0.05, 0.78, 0.96]
EVENT_T_S = 4.9
PX = 600.0


def _x_px(t):
    """Piecewise smoothstep through the keyframes, in pixels."""
    t = np.asarray(t, dtype=float)
    x = np.empty_like(t)
    for k, tk in enumerate(t):
        j = min(max(np.searchsorted(KEY_T, tk) - 1, 0), len(KEY_T) - 2)
        u = np.clip((tk - KEY_T[j]) / (KEY_T[j + 1] - KEY_T[j]), 0, 1)
        s = u * u * (3 - 2 * u)
        x[k] = KEY_X[j] + (KEY_X[j + 1] - KEY_X[j]) * s
    return x * PX


def _video_track(nan_frames=(), noise_px=1.5, fps=30.0, seed=1):
    rng = np.random.default_rng(seed)
    t = np.arange(0, 8.0, 1 / fps)
    x = _x_px(t) + rng.normal(0, noise_px, len(t))
    x[list(nan_frames)] = np.nan
    return MarkerTrack(t_s=t, x_px=x, y_px=np.full_like(x, 240.0), fps=fps, source="synthetic")


def _imu(offset_true_s, rate_hz=120.0, noise=0.5, seed=2):
    """IMU whose clock starts offset_true_s before the video clock (t_video = t_imu + offset)."""
    rng = np.random.default_rng(seed)
    t_imu = np.arange(0, 8.0, 1 / rate_hz)
    t_video = t_imu + offset_true_s
    h = 1e-3
    acc_x = (_x_px(t_video + h) - 2 * _x_px(t_video) + _x_px(t_video - h)) / h**2   # x''
    acc = np.zeros((len(t_imu), 3))
    acc[:, 0] = acc_x + rng.normal(0, noise, len(t_imu))
    acc[:, 2] = 9.81
    return ImuRecording(t_s=t_imu, acc=acc, gyr=np.zeros_like(acc), acc_unit="px/s^2",
                        gyr_unit="deg/s", source="synthetic")


def test_video_event_is_latest_minimum_before_push():
    ev = find_event_video(_video_track())
    assert ev.t_s == pytest.approx(EVENT_T_S, abs=0.15)


def test_video_event_survives_lost_frames():
    ev = find_event_video(_video_track(nan_frames=range(20, 40)))
    assert ev.t_s == pytest.approx(EVENT_T_S, abs=0.2)


def test_video_event_raises_when_marker_mostly_lost():
    track = _video_track(nan_frames=range(0, 200))
    with pytest.raises(ValueError, match="marker found in only"):
        find_event_video(track)


def test_sync_recovers_the_known_offset():
    offset_true = 1.7
    video_ev = find_event_video(_video_track())
    imu_ev = find_event_imu(_imu(offset_true))
    sync = estimate_offset(video_ev, imu_ev)
    assert sync.offset_s == pytest.approx(offset_true, abs=0.25)


def test_shift_changes_only_the_time_axis():
    imu = _imu(1.0)
    video_ev = find_event_video(_video_track())
    sync = estimate_offset(video_ev, find_event_imu(imu))
    shifted = shift_imu(imu, sync)
    assert np.array_equal(shifted.acc, imu.acc) and np.array_equal(shifted.gyr, imu.gyr)
    assert np.allclose(shifted.t_s - imu.t_s, sync.offset_s)
    assert shifted.acc is not imu.acc          # a copy, the original stays untouched


def test_still_event_onset_in_video_and_imu():
    from lugestart.sync.events import find_still_event_imu, find_still_event_video
    fps, rate = 30.0, 120.0
    t = np.arange(0, 6.0, 1 / fps)
    x = np.where(t < 2.0, 300.0, 300.0 + 200.0 * (t - 2.0))        # still 2 s, then moves
    track = MarkerTrack(t_s=t, x_px=x, y_px=np.full_like(x, 240.0), fps=fps, source="synthetic")
    ti = np.arange(0, 6.0, 1 / rate)
    gyr = np.zeros((len(ti), 3)); gyr[:, 0] = np.where(ti < 3.0, 0.0, 80.0)   # IMU clock +1 s
    imu = ImuRecording(t_s=ti, acc=np.zeros((len(ti), 3)), gyr=gyr,
                       acc_unit="m/s^2", gyr_unit="deg/s", source="synthetic")
    sync = estimate_offset(find_still_event_video(track), find_still_event_imu(imu))
    assert sync.offset_s == pytest.approx(-1.0, abs=0.1)


# ---- cross-check by correlation (quality of the sync) ----

def _imu_with_activity(offset_true_s, rate_hz=120.0):
    """IMU whose angular rate follows the marker speed, clock offset_true_s before the video."""
    t_imu = np.arange(0, 8.0, 1 / rate_hz)
    t_video = t_imu + offset_true_s
    speed = np.abs(np.gradient(_x_px(t_video), t_video))
    gyr = np.zeros((len(t_imu), 3))
    gyr[:, 1] = speed / 10.0
    return ImuRecording(t_s=t_imu, acc=np.zeros((len(t_imu), 3)), gyr=gyr, acc_unit="m/s^2",
                        gyr_unit="deg/s", source="synthetic")


def test_check_sync_good_when_events_and_correlation_agree():
    from lugestart.sync.estimate import check_sync
    track, imu = _video_track(), _imu_with_activity(1.0)
    sync = estimate_offset(find_event_video(track), find_event_imu(_imu(1.0)))
    sync = estimate_offset(sync.video_event, sync.video_event.__class__(t_s=sync.video_event.t_s - 1.0, label="imu"))
    checked = check_sync(sync, track, imu)
    assert checked.quality == "good", checked.note
    assert checked.check_offset_s == pytest.approx(1.0, abs=1 / 30)
    assert checked.check_corr > 0.9


def test_check_sync_doubtful_when_event_offset_is_wrong():
    from lugestart.models import Event
    from lugestart.sync.estimate import check_sync
    track, imu = _video_track(), _imu_with_activity(1.0)
    wrong = estimate_offset(Event(5.0, "v"), Event(3.5, "i"))        # offset 1.5 s, truth is 1.0 s
    checked = check_sync(wrong, track, imu)
    assert checked.quality == "doubtful"
    assert checked.check_offset_s == pytest.approx(1.0, abs=1 / 30)  # correlation still finds the truth
    assert "correlation says" in checked.note


def test_check_sync_doubtful_when_imu_is_flat():
    from lugestart.models import Event
    from lugestart.sync.estimate import check_sync
    track = _video_track()
    flat = _imu(1.0); flat.gyr[:] = 0
    checked = check_sync(estimate_offset(Event(5.0, "v"), Event(4.0, "i")), track, flat)
    assert checked.quality == "doubtful"


def test_manual_sync_uses_the_clicked_landmark_and_reports_manual():
    track, imu = _video_track(), _imu_with_activity(0.7)
    result = manual_sync(4.9, 4.9 - 0.7, track, imu)
    assert result.offset_s == pytest.approx(0.7)
    assert result.quality == "manual"
    assert "set by hand" in result.note


def test_auto_marks_are_ordered_and_marked_auto():
    from lugestart.sync.marks import auto_marks
    from lugestart.sync.estimate import estimate_offset
    track = _video_track()
    sync = estimate_offset(find_event_video(track), find_event_imu(_imu(0.0)))
    marks = auto_marks(track, sync)
    labels = [m.label for m in marks]
    assert "max extension" in labels and "peak speed" in labels
    assert all(m.source == "auto" for m in marks)
    assert [m.t_s for m in marks] == sorted(m.t_s for m in marks)
    ext = next(m for m in marks if m.label == "max extension")
    assert ext.t_s == pytest.approx(EVENT_T_S, abs=0.15)
    assert next(m for m in marks if m.label == "peak speed").t_s > ext.t_s   # the push comes after


def test_auto_marks_without_track_data_do_not_invent():
    from lugestart.sync.marks import auto_marks
    t = np.arange(0, 3, 1 / 30)
    flat = MarkerTrack(t_s=t, x_px=np.full_like(t, np.nan), y_px=np.full_like(t, np.nan), fps=30.0, source="x")
    assert auto_marks(flat, None) == []
