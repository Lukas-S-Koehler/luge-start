"""IMU file -> ImuRecording (requirement M1).

Status: STUB.

Do NOT assume the file layout. Open a real Xsens DOT export first, print the
header and the first rows, and write down the column names, the unit of the
time column, the sampling rate and the units of acceleration and angular rate
in docs/decisions.md. Then write the loader against that.
"""
from __future__ import annotations

from .models import ImuRecording


def load_imu(path: str) -> ImuRecording:
    """Read an IMU export and return acceleration and angular rate over time.

    Plan:
      1. Read the file (pandas.read_csv is the simplest start).
      2. Convert the timestamp column to seconds since the first sample.
      3. Pick the acceleration and angular-rate columns; keep units in the result.
      4. Raise a clear ValueError (shown in the GUI) if columns are missing.
    """
    raise NotImplementedError("M1: not implemented yet")
