"""Frame access for the video player (requirement O5): get frame by index or time.

Tracking reads a video once from start to end; the player jumps around, so it needs
random access. OpenCV seeking is exact for the files we record (every frame is a key
frame or close to one); sequential reads skip the seek, which is what playback does.
"""
from __future__ import annotations

import cv2
import numpy as np


def frame_index_at(t_frames_s: np.ndarray, t_s: float) -> int:
    """Index of the frame whose time is closest to t_s (clamped to the video)."""
    k = int(np.searchsorted(t_frames_s, t_s))
    if k <= 0:
        return 0
    if k >= len(t_frames_s):
        return len(t_frames_s) - 1
    return k if t_frames_s[k] - t_s < t_s - t_frames_s[k - 1] else k - 1


class VideoReader:
    """Random access to the frames of one video file. Close it when done."""

    def __init__(self, path: str) -> None:
        self._cap = cv2.VideoCapture(path)
        if not self._cap.isOpened():
            raise ValueError(f"Cannot open video: {path}")
        self.path = path
        self.frame_count = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.fps = float(self._cap.get(cv2.CAP_PROP_FPS))
        self._next = 0                                   # index the next sequential read returns
        self._last: tuple[int, np.ndarray] | None = None  # newest frame, so repeated asks cost nothing

    def frame(self, index: int) -> np.ndarray | None:
        """BGR frame `index` (clamped to the video), or None if it cannot be decoded."""
        if self.frame_count > 0:
            index = min(max(index, 0), self.frame_count - 1)
        if self._last is not None and self._last[0] == index:
            return self._last[1]
        if index != self._next:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, image = self._cap.read()
        if not ok:
            self._next = -1                              # position unknown: force a seek next time
            return None
        self._next = index + 1
        self._last = (index, image)
        return image

    def close(self) -> None:
        self._cap.release()
