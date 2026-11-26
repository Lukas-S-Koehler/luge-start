"""Bundle round trip: save, load, identical data; clear errors for bad folders."""
import json

import numpy as np
import pytest

from lugestart.io.bundle import is_bundle, load_bundle, save_bundle
from lugestart.models import Annotation, Event, MarkerTrack, Recording, SyncResult

IMU_CSV = "SampleTimeFine,Acc_X,Acc_Y,Acc_Z,Gyr_X,Gyr_Y,Gyr_Z\n" + "".join(
    f"{1_000_000 + i * 8333},{i * 0.1},0.0,9.81,0.0,{i},0.0\n" for i in range(50))


def _recording(tmp_path, with_sync=True):
    video, imu = tmp_path / "in.mp4", tmp_path / "in_imu.csv"
    video.write_bytes(b"not really a video")
    imu.write_text(IMU_CSV)
    t = np.arange(10) / 30.0
    x = np.linspace(100, 200, 10)
    x[3] = np.nan
    track = MarkerTrack(t_s=t, x_px=x, y_px=np.full(10, 240.0), fps=30.0, source=str(video),
                        size_px=np.where(np.isnan(x), np.nan, 80.0),
                        method=np.where(np.isnan(x), "", "plain"))
    sync = SyncResult(offset_s=1.25, video_event=Event(2.0, "v"), imu_event=Event(0.75, "i"),
                      quality="good", check_offset_s=1.24, check_corr=0.9, check_margin=0.3,
                      note="ok") if with_sync else None
    return Recording(name="take1", video_path=str(video), imu_path=str(imu), track=track, sync=sync,
                     annotations=[Annotation(1.5, "1st push")], meta={"operator": "L"})


def test_round_trip_keeps_everything(tmp_path):
    rec = _recording(tmp_path)
    save_bundle(rec, str(tmp_path / "out"))
    assert is_bundle(str(tmp_path / "out"))
    back = load_bundle(str(tmp_path / "out"))
    assert back.name == "take1" and back.meta["operator"] == "L"
    assert np.allclose(back.track.t_s, rec.track.t_s)
    assert np.allclose(back.track.x_px, rec.track.x_px, equal_nan=True)
    assert back.track.fps == 30.0 and list(back.track.method[:4]) == ["plain", "plain", "plain", ""]
    assert back.sync == rec.sync
    assert back.annotations == rec.annotations
    assert len(back.imu.t_s) >= 49                      # IMU re-read from the copied raw csv


def test_raw_files_are_copied_unchanged(tmp_path):
    save_bundle(_recording(tmp_path), str(tmp_path / "out"))
    assert (tmp_path / "out" / "imu.csv").read_text() == IMU_CSV
    assert (tmp_path / "out" / "video.mp4").read_bytes() == b"not really a video"


def test_unsynced_recording_has_no_sync_file(tmp_path):
    save_bundle(_recording(tmp_path, with_sync=False), str(tmp_path / "out"))
    assert not (tmp_path / "out" / "sync.json").exists()
    assert load_bundle(str(tmp_path / "out")).sync is None


def test_resaving_into_the_same_folder_works(tmp_path):
    save_bundle(_recording(tmp_path), str(tmp_path / "out"))
    again = load_bundle(str(tmp_path / "out"))
    again.annotations.append(Annotation(3.0, "2nd"))
    save_bundle(again, str(tmp_path / "out"))
    assert len(load_bundle(str(tmp_path / "out")).annotations) == 2


def test_not_a_bundle_and_wrong_version(tmp_path):
    with pytest.raises(ValueError, match="not a recording bundle"):
        load_bundle(str(tmp_path))
    save_bundle(_recording(tmp_path), str(tmp_path / "out"))
    meta = tmp_path / "out" / "meta.json"
    d = json.loads(meta.read_text())
    d["schema_version"] = 99
    meta.write_text(json.dumps(d))
    with pytest.raises(ValueError, match="schema version 99"):
        load_bundle(str(tmp_path / "out"))


def test_save_without_raw_files_fails_clearly(tmp_path):
    rec = _recording(tmp_path)
    rec.video_path = str(tmp_path / "missing.mp4")
    with pytest.raises(ValueError, match="video not found"):
        save_bundle(rec, str(tmp_path / "out"))
