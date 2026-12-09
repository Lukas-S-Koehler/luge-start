"""IMU file -> ImuRecording (requirement M1).

Reads Xsens DOT CSV files. Two layouts were seen on real files (see
docs/decisions.md, "Findings from real data"):

  * phone app export: a few metadata lines (sep=, DeviceTag, ...), a blank
    line, then a header row starting with PacketCounter.
  * Movella DOT PC SDK export: one header row starting with SampleTimeFine.

Both have SampleTimeFine (microseconds), Acc_X/Y/Z and Gyr_X/Y/Z.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..models import ImuRecording

# The files carry no units. The Xsens DOT manual gives m/s^2 and deg/s, and the
# data agree (about 10.3 on one acc axis at rest, gyro up to a few hundred).
ACC_UNIT = "m/s^2"
GYR_UNIT = "deg/s"

_TIME_COL = "SampleTimeFine"
_ACC_COLS = ["Acc_X", "Acc_Y", "Acc_Z"]
_GYR_COLS = ["Gyr_X", "Gyr_Y", "Gyr_Z"]


def _find_header_row(path: str) -> int:
    """Return the 0-based line number of the column header row.

    Why: the phone export has metadata lines before the header, the SDK
    export does not, so the header position is not fixed.
    """
    with open(path, encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f):
            if line.startswith(_TIME_COL) or line.startswith("PacketCounter"):
                return i
            if i > 50:
                break
    raise ValueError(
        f"{path}: no header row with '{_TIME_COL}' found in the first 50 lines. "
        "Is this an Xsens DOT CSV export?"
    )


def _drop_startup_row(df: pd.DataFrame) -> pd.DataFrame:
    """Drop the first row if acc and gyro are exactly zero.

    Why: both real files start with an all-zero row, which is not a
    measurement and would show as a spike in the plots.
    """
    first = df.iloc[0]
    if (first[_ACC_COLS + _GYR_COLS] == 0).all():
        return df.iloc[1:].reset_index(drop=True)
    return df


def load_imu(path: str) -> ImuRecording:
    """Read an IMU export and return acceleration and angular rate over time.

    Returns an ImuRecording with t_s in seconds since the first sample, acc and
    gyr as (M, 3) arrays in x, y, z order. Raises ValueError with a readable
    message if the file is not an Xsens DOT export or has no samples.
    """
    header_row = _find_header_row(path)
    df = pd.read_csv(path, skiprows=header_row)

    missing = [c for c in [_TIME_COL] + _ACC_COLS + _GYR_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}. Found: {list(df.columns)}")

    df = df.dropna(subset=[_TIME_COL])
    if df.empty:
        raise ValueError(f"{path}: no samples after the header.")
    df = _drop_startup_row(df)

    t_us = df[_TIME_COL].to_numpy(dtype=np.int64)
    t_s = (t_us - t_us[0]) * 1e-6

    return ImuRecording(
        t_s=t_s,
        acc=df[_ACC_COLS].to_numpy(dtype=float),
        gyr=df[_GYR_COLS].to_numpy(dtype=float),
        acc_unit=ACC_UNIT,
        gyr_unit=GYR_UNIT,
        source=path,
    )
