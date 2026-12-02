"""Tests for lugestart.vision.tracker on a synthetic video (marker drawn by OpenCV)."""
import cv2
import numpy as np
import pytest

from lugestart.vision.tracker import ARUCO_DICT, track_marker, times_path

W, H, FPS, N = 640, 480, 30, 40


def _marker_image(marker_id: int, size_px: int = 80) -> np.ndarray:
    dictionary = cv2.aruco.getPredefinedDictionary(ARUCO_DICT)
    img = cv2.aruco.generateImageMarker(dictionary, marker_id, size_px)
    return cv2.copyMakeBorder(img, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)  # white quiet zone


def _write_video(path, centres, marker_id=42, fps=FPS):
    """centres: list of (x, y) or None (marker hidden) per frame."""
    marker = _marker_image(marker_id)
    mh, mw = marker.shape
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    for c in centres:
        frame = np.full((H, W, 3), 128, np.uint8)
        if c is not None:
            x0, y0 = int(c[0] - mw / 2), int(c[1] - mh / 2)
            frame[y0:y0 + mh, x0:x0 + mw] = cv2.cvtColor(marker, cv2.COLOR_GRAY2BGR)
        writer.write(frame)
    writer.release()


def test_tracks_moving_marker_and_marks_hidden_frames_nan(tmp_path):
    centres = [(150 + 8 * i, 240.0) for i in range(N)]
    centres[10] = None
    centres[11] = None
    video = tmp_path / "v.mp4"
    _write_video(video, centres)

    track = track_marker(str(video))

    assert len(track.t_s) == N
    assert np.isnan(track.x_px[10]) and np.isnan(track.x_px[11])
    seen = ~np.isnan(track.x_px)
    expected = np.array([c[0] for c in centres if c is not None])
    assert np.allclose(track.x_px[seen], expected, atol=2.0)      # pixel accuracy
    assert np.allclose(track.y_px[seen], 240.0, atol=2.0)
    assert np.isclose(track.fps, FPS, atol=0.5)
    assert np.isclose(track.t_s[1], 1 / FPS, atol=1e-3)


def _dark_frame_with(marker_gray: np.ndarray) -> np.ndarray:
    frame = np.full((H, W, 3), 20, np.uint8)            # dark screen / dark room
    h, w = marker_gray.shape
    frame[100:100 + h, 200:200 + w] = cv2.cvtColor(marker_gray, cv2.COLOR_GRAY2BGR)
    return frame


def test_marker_must_be_completely_inside_the_frame():
    """Real-life failure of 2026-11-11: the marker on a laptop screen was cut off by the
    bottom edge of the camera image and was never detected (0 of 452 frames)."""
    from lugestart.vision.tracker import find_marker_centre, make_detector
    dictionary = cv2.aruco.getPredefinedDictionary(ARUCO_DICT)
    marker = cv2.aruco.generateImageMarker(dictionary, 42, 160)
    marker = cv2.copyMakeBorder(marker, 60, 60, 60, 60, cv2.BORDER_CONSTANT, value=255)
    detector = make_detector()

    whole = _dark_frame_with(marker)                       # marker at y=100..380, frame height 480
    assert find_marker_centre(detector, whole, 42) is not None

    cut = whole[:240]                                      # bottom half of the marker is outside the image
    assert find_marker_centre(detector, cut, 42) is None


def test_wrong_marker_id_is_never_found(tmp_path):
    video = tmp_path / "v.mp4"
    _write_video(video, [(300.0, 240.0)] * 5, marker_id=7)
    track = track_marker(str(video), marker_id=42)
    assert np.isnan(track.x_px).all()


def test_sidecar_times_override_video_fps(tmp_path):
    video = tmp_path / "v.mp4"
    _write_video(video, [(300.0, 240.0)] * 5)
    np.savetxt(times_path(str(video)), [0.5, 0.6, 0.7, 0.8, 0.9], header="t_s", comments="")
    track = track_marker(str(video))
    assert np.allclose(track.t_s, [0, 0.1, 0.2, 0.3, 0.4])
    assert np.isclose(track.fps, 10.0)


def test_missing_video_raises_clear_error(tmp_path):
    with pytest.raises(ValueError, match="Cannot open video"):
        track_marker(str(tmp_path / "nope.mp4"))


def test_quality_fields_and_roi_search(tmp_path):
    centres = [(150 + 8 * i, 240.0) for i in range(N)]
    centres[10] = None
    video = tmp_path / "v.mp4"
    _write_video(video, centres)
    track = track_marker(str(video))
    assert track.found.sum() == N - 1
    assert np.allclose(track.size_px[track.found], 80, atol=4)      # marker is 80 px wide
    assert np.isnan(track.size_px[10]) and track.method[10] == ""
    assert track.method[0] == "plain"                                # first frame: full search
    assert all(m.startswith("roi:") for m in track.method[12:])     # after the gap it is followed in a ROI


def test_marker_jumping_out_of_the_roi_is_recovered(tmp_path):
    centres = [(120.0, 100.0)] * 5 + [(520.0, 380.0)] * 5          # jump of ~570 px in one frame
    video = tmp_path / "v.mp4"
    _write_video(video, centres)
    track = track_marker(str(video))
    assert track.found.all()
    assert np.allclose(track.x_px[5:], 520.0, atol=2.0)
    assert not track.method[5].startswith("roi:")                    # fell back to the full frame


def test_smooth_times_removes_jitter_but_keeps_stalls():
    import numpy as np
    from lugestart.vision.tracker import _smooth_times
    rng = np.random.default_rng(0)
    clean = np.arange(100) / 30.0
    smooth = _smooth_times(clean + rng.normal(0, 0.005, 100))
    assert np.abs(smooth - clean).max() < 0.005          # jitter gone, line matches the clock
    stalled = clean.copy()
    stalled[50:] += 0.3                                   # 300 ms stall: dropped frames
    assert np.array_equal(_smooth_times(stalled), stalled)
