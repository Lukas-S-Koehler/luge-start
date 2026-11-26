"""The committed example bundle must open and sync without any sensor or camera."""
import os

from lugestart.io.bundle import load_bundle

SAMPLE = os.path.join(os.path.dirname(__file__), "..", "samples", "synthetic_start")


def test_sample_bundle_loads_and_is_synchronised_good():
    rec = load_bundle(SAMPLE)
    assert rec.track is not None and rec.imu is not None and rec.sync is not None
    assert rec.sync.quality == "good"
    assert abs(rec.sync.offset_s - (-0.40)) < 0.05     # ground truth from tools/make_sample.py
    assert len(rec.annotations) == 3
    assert rec.meta["marker_size_mm"] == 150.0
