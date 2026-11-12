"""Record on an Xsens DOT from the laptop (requirement M1), over Bluetooth.

Flow: connect -> start a timed onboard recording at 120 Hz -> wait until the
sensor stops -> export the recording over Bluetooth to a CSV in data/.
Why onboard recording: live streaming is limited to 60 Hz, 120 Hz is only
available when recording on the sensor (Xsens DOT manual, "Measurement").
The sensor records by itself, so a Bluetooth drop during the movement loses
nothing.

Adapted from the Movella DOT PC SDK 2023.6 examples (xdpchandler.py,
movelladot_pc_sdk_onboard_recording.py, movelladot_pc_sdk_data_export.py),
Copyright Movella Technologies B.V., used under the Movella XDPC licence.
The SDK needs Python 3.10 and numpy<2; it is imported lazily so the rest of
the app still runs without it.
"""
from __future__ import annotations

import time
from typing import Callable

# Sensor "blau". Address taken from the file name of its export,
# blau_D422CD004542_...csv. [CONFIRM] with a scan if the sensor is exchanged.
DEFAULT_IMU_ADDRESS = "D4:22:CD:00:45:42"
RECORDING_RATE_HZ = 120

SCAN_TIMEOUT_S = 20
EXPORT_TIMEOUT_S = 90


class ImuRecorderError(RuntimeError):
    """Raised with a message that can be shown to the user as is."""


def _load_sdk():
    try:
        import movelladot_pc_sdk
    except ImportError as err:
        raise ImuRecorderError(
            "Movella DOT SDK is not installed in this Python. Use the project's "
            f".venv (Python 3.10, numpy<2). Details: {err}"
        ) from err
    return movelladot_pc_sdk


def _make_callback_class(sdk):
    """Build the callback class at runtime because the base class lives in the SDK."""

    class _Callback(sdk.XsDotCallback):
        def __init__(self, address: str):
            sdk.XsDotCallback.__init__(self)
            self.address = address
            self.detected = []
            self.recording_stopped = False
            self.export_done = False
            self.error_text = ""

        def onAdvertisementFound(self, port_info):
            known = [p.bluetoothAddress() for p in self.detected]
            if port_info.bluetoothAddress() == self.address and self.address not in known:
                self.detected.append(port_info)

        def onError(self, result, error_string):
            self.error_text = str(error_string)

        def onRecordingStopped(self, device):
            self.recording_stopped = True

        def onRecordedDataDone(self, device):
            self.export_done = True

    return _Callback


class ImuRecorder:
    """One connected DOT. Call connect(), start(), export(), close() in that order."""

    def __init__(self, address: str = DEFAULT_IMU_ADDRESS,
                 log: Callable[[str], None] = print) -> None:
        self.address = address
        self.log = log
        self._sdk = _load_sdk()
        self._callback = _make_callback_class(self._sdk)(address)
        self._manager = None
        self._device = None

    def connect(self) -> None:
        sdk = self._sdk
        self._manager = sdk.XsDotConnectionManager()
        self._manager.addXsDotCallbackHandler(self._callback)

        self.log(f"Scanning for IMU {self.address} ...")
        self._manager.enableDeviceDetection()
        t0 = time.time()
        while not self._callback.detected and time.time() - t0 < SCAN_TIMEOUT_S:
            time.sleep(0.1)
        self._manager.disableDeviceDetection()
        if not self._callback.detected:
            raise ImuRecorderError(
                f"IMU {self.address} not found. Is it switched on, charged, and "
                "not connected to the Xsens DOT phone app?"
            )

        port_info = self._callback.detected[0]
        # Bluetooth connections sometimes fail on the first try (SDK example).
        if not self._manager.openPort(port_info) and not self._manager.openPort(port_info):
            raise ImuRecorderError(f"Could not connect to IMU: {self._manager.lastResultText()}")
        self._device = self._manager.device(port_info.deviceId())
        if self._device is None:
            raise ImuRecorderError("Connected, but the SDK returned no device object.")
        self.log(f"Connected to IMU '{self._device.deviceTagName()}'.")

    def start(self, duration_s: int) -> None:
        """Start a timed recording on the sensor. Returns immediately."""
        if not self._device.setOutputRate(RECORDING_RATE_HZ):
            raise ImuRecorderError(f"Could not set {RECORDING_RATE_HZ} Hz: {self._device.lastResultText()}")
        self._callback.recording_stopped = False
        if not self._device.startTimedRecording(int(duration_s)):
            raise ImuRecorderError(f"Could not start recording: {self._device.lastResultText()}")
        self.log(f"IMU recording for {duration_s} s at {RECORDING_RATE_HZ} Hz.")

    def wait_until_stopped(self, duration_s: int) -> None:
        t0 = time.time()
        while not self._callback.recording_stopped and time.time() - t0 < duration_s + 10:
            time.sleep(0.1)
        if not self._callback.recording_stopped:
            raise ImuRecorderError("The IMU did not report that the recording stopped.")

    def export(self, csv_path: str) -> None:
        """Copy the newest recording from the sensor to csv_path (Bluetooth)."""
        sdk = self._sdk
        dev = self._device
        columns = sdk.XsIntArray()
        for item in (sdk.RecordingData_Timestamp, sdk.RecordingData_Euler,
                     sdk.RecordingData_Acceleration, sdk.RecordingData_AngularVelocity,
                     sdk.RecordingData_Status):
            columns.push_back(item)

        index = dev.recordingCount()  # newest recording, 1-based
        self._callback.export_done = False
        if not dev.selectExportData(columns):
            raise ImuRecorderError(f"Could not select export data: {dev.lastResultText()}")
        if not dev.enableLogging(csv_path):
            raise ImuRecorderError(f"Could not open {csv_path}: {dev.lastResultText()}")
        if not dev.startExportRecording(index):
            raise ImuRecorderError(f"Could not start export: {dev.lastResultText()}")

        self.log("Exporting IMU data over Bluetooth ...")
        t0 = time.time()
        while not self._callback.export_done and time.time() - t0 < EXPORT_TIMEOUT_S:
            time.sleep(0.1)
        dev.disableLogging()
        if not self._callback.export_done:
            dev.stopExportRecording()
            raise ImuRecorderError("IMU export timed out. Try again with the sensor closer to the laptop.")
        self.log(f"IMU data saved to {csv_path}")

    def close(self) -> None:
        if self._manager is not None:
            self._manager.close()
            self._manager = None
            self._device = None
