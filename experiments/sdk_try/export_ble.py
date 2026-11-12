"""Export the latest onboard recording of the whitelisted DOT over Bluetooth.

Adapted from the Movella DOT PC SDK example movelladot_pc_sdk_data_export.py
(Copyright Movella Technologies B.V.). The SDK example uses a USB connection;
here we scan and connect over BLE instead, as the manual allows for short
recordings. Experiment only, not part of the lugestart package.
"""
from xdpchandler import *


if __name__ == "__main__":
    xdpcHandler = XdpcHandler()

    if not xdpcHandler.initialize():
        xdpcHandler.cleanup()
        exit(-1)

    xdpcHandler.scanForDots()
    if len(xdpcHandler.detectedDots()) == 0:
        print("No Movella DOT device(s) found (is it awake and not connected to the phone app?).")
        xdpcHandler.cleanup()
        exit(-1)

    xdpcHandler.connectDots()
    if len(xdpcHandler.connectedDots()) == 0:
        print("Could not connect to any Movella DOT device(s). Aborting.")
        xdpcHandler.cleanup()
        exit(-1)

    # Units in the exported file: see docs/decisions.md.
    exportData = movelladot_pc_sdk.XsIntArray()
    exportData.push_back(movelladot_pc_sdk.RecordingData_Timestamp)
    exportData.push_back(movelladot_pc_sdk.RecordingData_Euler)
    exportData.push_back(movelladot_pc_sdk.RecordingData_Acceleration)
    exportData.push_back(movelladot_pc_sdk.RecordingData_AngularVelocity)
    exportData.push_back(movelladot_pc_sdk.RecordingData_Status)

    device = xdpcHandler.connectedDots()[0]

    recordingIndex = device.recordingCount()  # 1-based index of the newest recording
    print(f"Recordings on the sensor: {recordingIndex}")
    recInfo = device.getRecordingInfo(recordingIndex)
    if recInfo.empty():
        print(f"Could not get recording info. Reason: {device.lastResultText()}")
    else:
        print(f"Recording [{recordingIndex}], size {recInfo.storageSize()} bytes, "
              f"time {recInfo.totalRecordingTime()} s")

    tag = device.deviceTagName()
    csvFilename = f"export_{tag}_{recordingIndex}.csv"
    print(f"Exporting recording {recordingIndex} to {csvFilename}")

    if not device.selectExportData(exportData):
        print(f"Could not select export data. Reason: {device.lastResultText()}")
    elif not device.enableLogging(csvFilename):
        print(f"Could not open logfile. Reason: {device.lastResultText()}")
    elif not device.startExportRecording(recordingIndex):
        print(f"Could not export recording. Reason: {device.lastResultText()}")
    else:
        # Bluetooth is slower than USB: allow 60 s for a short recording.
        startTime = movelladot_pc_sdk.XsTimeStamp_nowMs()
        while not xdpcHandler.exportDone() and movelladot_pc_sdk.XsTimeStamp_nowMs() - startTime <= 60000:
            time.sleep(0.1)

        if xdpcHandler.exportDone():
            print("File export finished!")
        else:
            print("Timed out, stopping export.")
            if not device.stopExportRecording():
                print(f"Stop export failed. Reason: {device.lastResultText()}")

        print(f"Received {xdpcHandler.packetsReceived()} data packets from the recording.")

    device.disableLogging()
    xdpcHandler.cleanup()
