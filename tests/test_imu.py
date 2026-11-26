"""Tests for lugestart.io.imu_csv using tiny synthetic files (no real data in git)."""
import numpy as np
import pytest

from lugestart.io.imu_csv import load_imu

SDK_LAYOUT = (
    "SampleTimeFine,Acc_X,Acc_Y,Acc_Z,Gyr_X,Gyr_Y,Gyr_Z,Euler_X,Euler_Y,Euler_Z,Status\n"
    "1000000,0,0,0,0,0,0,0,0,0,0\n"
    "1008333,1,2,9.8,10,20,30,0,0,0,0\n"
    "1016666,1.5,2.5,9.7,11,21,31,0,0,0,0\n"
)

PHONE_LAYOUT = (
    "sep=,\n"
    "DeviceTag:,test\n"
    "FirmwareVersion:,3.0.0\n"
    "\n"
    "PacketCounter,SampleTimeFine,Euler_X,Euler_Y,Euler_Z,Acc_X,Acc_Y,Acc_Z,Gyr_X,Gyr_Y,Gyr_Z\n"
    "0,5000000,0,0,0,0,0,0,0,0,0\n"
    "1,5008333,0,0,0,1,2,9.8,10,20,30\n"
    "2,5016666,0,0,0,1.5,2.5,9.7,11,21,31\n"
)


@pytest.mark.parametrize("text", [SDK_LAYOUT, PHONE_LAYOUT])
def test_both_layouts_give_same_result(tmp_path, text):
    p = tmp_path / "imu.csv"
    p.write_text(text)
    rec = load_imu(str(p))
    # zero start-up row dropped, time starts at 0 s, 120 Hz spacing
    assert rec.t_s.shape == (2,)
    assert rec.t_s[0] == 0.0
    assert np.isclose(rec.t_s[1], 0.008333)
    assert rec.acc.shape == (2, 3) and rec.gyr.shape == (2, 3)
    assert rec.acc[0].tolist() == [1, 2, 9.8]
    assert rec.gyr[1].tolist() == [11, 21, 31]


def test_missing_columns_raise_clear_error(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("SampleTimeFine,Acc_X\n1,2\n")
    with pytest.raises(ValueError, match="missing columns"):
        load_imu(str(p))


def test_not_an_xsens_file_raises_clear_error(tmp_path):
    p = tmp_path / "other.csv"
    p.write_text("a,b,c\n1,2,3\n")
    with pytest.raises(ValueError, match="no header row"):
        load_imu(str(p))
