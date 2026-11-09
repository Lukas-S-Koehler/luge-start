"""Video file -> MarkerTrack (requirement M2).

Status: STUB. Start from notebooks/01_ArUco_Marker_Tracking.ipynb
(coloured-marker version: notebooks/00_Colored_Marker_Tracking.ipynb).
"""
from __future__ import annotations

from .models import MarkerTrack


def track_marker(video_path: str, marker_id: int = 42) -> MarkerTrack:
    """Track one ArUco marker through a video.

    Plan:
      1. Open the video with cv2.VideoCapture; read fps and frame count.
      2. For each frame: convert to gray, detect markers (cv2.aruco.ArucoDetector).
      3. If the wanted ID is found, store the centre of its four corners; else NaN.
      4. Build t_s from the frame index and the real fps.
      5. Return a MarkerTrack. Never raise because the marker was lost in some frames.

    Pitfalls to check on real data (write findings into docs/decisions.md):
      - Reported fps can be wrong; compare frame_count / fps with the video length.
      - Motion blur at high speed makes the marker undetectable; check exposure.
      - Raw x(t) is noisy; filtering belongs in events.py, not here.
    """
    raise NotImplementedError("M2: not implemented yet")
