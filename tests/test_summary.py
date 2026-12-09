"""Start summary on synthetic data: the numbers come from the landmarks and the IMU push."""
import numpy as np

from lugestart.analysis.summary import start_summary
from lugestart.models import Annotation, ImuRecording, MarkerTrack


def test_summary_reads_landmarks_and_imu_push():
    t = np.arange(0, 6, 1 / 30)
    x = 500 + 100 * np.sin(2 * np.pi * t / 2.0) * (t > 1)
    track = MarkerTrack(t_s=t, x_px=x, y_px=np.full_like(x, 300.0), fps=30.0, source="synthetic")
    ti = np.arange(0, 6, 1 / 120)
    acc = np.zeros((len(ti), 3))
    acc[:, 2] = 9.81
    acc[(ti >= 4.0) & (ti < 4.5), 0] = 2.0              # a 0.5 s push of 2 m/s^2 -> +1 m/s
    imu = ImuRecording(ti, acc, np.zeros_like(acc), "m/s^2", "deg/s", "synthetic")
    marks = [Annotation(1.0, "movement start", "auto"), Annotation(4.0, "max extension", "auto")]
    rows = dict(start_summary(track, imu, marks).rows)
    assert rows["rocking phase"] == "3.00 s"
    peak = float(rows["push: peak acceleration (IMU)"].split()[0])
    gain = float(rows["push: speed gained (IMU)"].split()[0])
    assert 1.5 < peak < 2.3                              # low-passed edges ring a little
    assert 0.8 < gain < 1.2
