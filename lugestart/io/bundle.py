"""Read and write a recording bundle (plan section 6, requirements O2 and O4).

One folder holds everything about a recording, so the app never depends on loose files:

  meta.json         schema_version, name, created, free notes
  video.mp4         the video as recorded (copied)
  frame_times.csv   t_s of every frame
  imu.csv           the raw Xsens export (copied, never modified)
  track.csv         cached marker tracking: t_s, x_px, y_px, found, size_px, method
  sync.json         offset and quality (only when synchronised)
  annotations.json  user markers on the video clock

Raw files are only copied; everything else can be regenerated.
"""
from __future__ import annotations

import dataclasses
import json
import os
import shutil
from datetime import datetime

import numpy as np
import pandas as pd

from ..imu.processing import to_sled_frame
from ..models import Annotation, Event, MarkerTrack, Recording, SyncResult
from .imu_csv import load_imu

SCHEMA_VERSION = 1
_TRACK_COLS = ["t_s", "x_px", "y_px", "found", "size_px", "method"]


def is_bundle(folder: str) -> bool:
    return os.path.isfile(os.path.join(folder, "meta.json"))


def _copy(src: str, dst: str) -> None:
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copy2(src, dst)


def _write_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def save_bundle(rec: Recording, folder: str) -> None:
    """Write `rec` into `folder` (created if needed). Raises ValueError if raw files are missing."""
    for what, path in (("video", rec.video_path), ("IMU file", rec.imu_path)):
        if not path or not os.path.isfile(path):
            raise ValueError(f"Cannot save: {what} not found: {path}")
    os.makedirs(folder, exist_ok=True)
    _copy(rec.video_path, os.path.join(folder, "video.mp4"))
    _copy(rec.imu_path, os.path.join(folder, "imu.csv"))

    meta = dict(rec.meta)
    meta.update(schema_version=SCHEMA_VERSION, name=rec.name,
                created=meta.get("created") or datetime.now().isoformat(timespec="seconds"))
    if rec.track is not None:
        t = rec.track
        meta["fps"] = t.fps
        pd.DataFrame({
            "t_s": t.t_s, "x_px": t.x_px, "y_px": t.y_px, "found": t.found,
            "size_px": t.size_px if t.size_px is not None else np.nan,
            "method": t.method if t.method is not None else "",
        })[_TRACK_COLS].to_csv(os.path.join(folder, "track.csv"), index=False)
        pd.DataFrame({"t_s": t.t_s}).to_csv(os.path.join(folder, "frame_times.csv"), index=False)
    if rec.sync is not None:
        _write_json(os.path.join(folder, "sync.json"), dataclasses.asdict(rec.sync))
    _write_json(os.path.join(folder, "annotations.json"), [dataclasses.asdict(a) for a in rec.annotations])
    _write_json(os.path.join(folder, "meta.json"), meta)   # last: a folder with meta.json is complete


def load_bundle(folder: str) -> Recording:
    """Read a bundle. Raises ValueError with a readable message if it is not one or is too new."""
    meta_path = os.path.join(folder, "meta.json")
    if not os.path.isfile(meta_path):
        raise ValueError(f"{folder} is not a recording bundle (no meta.json).")
    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    version = meta.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ValueError(f"{folder}: bundle schema version {version}, this app reads version {SCHEMA_VERSION}. "
                         "Update the app or re-save the recording.")
    video, imu_path = os.path.join(folder, "video.mp4"), os.path.join(folder, "imu.csv")
    for path in (video, imu_path):
        if not os.path.isfile(path):
            raise ValueError(f"{folder}: bundle is missing {os.path.basename(path)}.")

    track = None
    track_path = os.path.join(folder, "track.csv")
    if os.path.isfile(track_path):
        df = pd.read_csv(track_path)
        track = MarkerTrack(
            t_s=df["t_s"].to_numpy(float), x_px=df["x_px"].to_numpy(float), y_px=df["y_px"].to_numpy(float),
            fps=float(meta["fps"]), source=video,
            size_px=df["size_px"].to_numpy(float), method=df["method"].fillna("").to_numpy(str))

    sync = None
    sync_path = os.path.join(folder, "sync.json")
    if os.path.isfile(sync_path):
        with open(sync_path, encoding="utf-8") as f:
            d = json.load(f)
        d["video_event"], d["imu_event"] = Event(**d["video_event"]), Event(**d["imu_event"])
        sync = SyncResult(**d)
        if "forward_sign" not in d and sync.imu_forward and track is not None:
            sync = _upgrade_direction(sync, track)

    annotations = []
    ann_path = os.path.join(folder, "annotations.json")
    if os.path.isfile(ann_path):
        with open(ann_path, encoding="utf-8") as f:
            annotations = [Annotation(**a) for a in json.load(f)]

    imu = load_imu(imu_path)
    if sync is not None and sync.imu_to_sled is not None:
        imu = to_sled_frame(imu, sync.imu_to_sled)     # raw file stays raw; the sled frame is derived
    return Recording(name=meta.get("name", os.path.basename(folder)), video_path=video, imu_path=imu_path,
                     imu=imu, track=track, sync=sync, annotations=annotations, meta=meta)


def _upgrade_direction(sync: SyncResult, track: MarkerTrack) -> SyncResult:
    """Bundles saved before 2026-12-09 evening have the IMU x along image +x, not along the
    direction of travel. Add the direction and turn the sled frame by 180 deg if needed."""
    from ..sync.xcorr import push_direction        # local import: io must not depend on sync at load
    sign = push_direction(track) or 1
    rotation = sync.imu_to_sled
    if sign < 0 and rotation is not None:
        rotation = (np.diag([-1.0, -1.0, 1.0]) @ np.asarray(rotation, float)).tolist()
    return dataclasses.replace(sync, forward_sign=sign, imu_to_sled=rotation)

