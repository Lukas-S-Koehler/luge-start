"""Tkinter application (requirements M4, plus the glue for M1-M3).

The Measurement tab holds the buttons, a status line and one matplotlib figure
with three stacked plots that share the time axis: IMU acceleration, IMU
angular rate, marker position from the video. After "Synchronise" the IMU time
axis is shifted onto the video timeline and the sync event is drawn in all plots.

Widgets are explained step by step in notebooks/02_Tkinter_GUI.ipynb.
Errors (wrong file, marker lost, sensor not found, ...) go to the status line;
the app keeps running (project rule 9).

Long jobs (recording, tracking) run in a worker thread. A worker never touches
a widget: it puts a function into a queue and the Tk thread runs it (poll).
"""
from __future__ import annotations

import os
import queue
import threading
import time
import tkinter as tk
from typing import Callable
from tkinter import filedialog, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .events import find_event_imu, find_event_video
from .imu import load_imu
from .imu_recorder import DEFAULT_IMU_ADDRESS, ImuRecorder, ImuRecorderError
from .models import ImuRecording, MarkerTrack, SyncResult
from .sync import estimate_offset, shift_imu
from .video_tracking import preview_camera, record_webcam, track_marker

DATA_DIR = "data"
IMU_MARGIN_S = 2     # IMU records a bit longer than the video so both contain the event


class App:
    def __init__(self, window: tk.Tk) -> None:
        self.window = window
        self.imu: ImuRecording | None = None
        self.track: MarkerTrack | None = None
        self.sync: SyncResult | None = None
        self.imu_shifted: ImuRecording | None = None
        self._jobs: queue.Queue[Callable[[], None]] = queue.Queue()
        self._buttons: list[ttk.Button] = []

        window.title("Luge Start")
        window.geometry("1100x800")

        notebook = ttk.Notebook(window)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)
        self.measurement_tab = ttk.Frame(notebook)
        analysis_tab = ttk.Frame(notebook)
        notebook.add(self.measurement_tab, text="Measurement")
        notebook.add(analysis_tab, text="Analysis")
        ttk.Label(analysis_tab, text="Analysis: optional (O4, O5, O6)").pack(pady=20)

        self._build_measurement_tab()
        self.redraw()
        self._poll_jobs()

    # ---- layout ---------------------------------------------------------

    def _add_button(self, parent, text: str, command) -> None:
        button = ttk.Button(parent, text=text, command=command)
        button.pack(side="left", padx=4)
        self._buttons.append(button)

    def _build_measurement_tab(self) -> None:
        files = ttk.Frame(self.measurement_tab)
        files.pack(fill="x", pady=(0, 4))
        self._add_button(files, "Load IMU file", self.on_load_imu)
        self._add_button(files, "Load video", self.on_load_video)
        self._add_button(files, "Synchronise", self.on_sync)

        record = ttk.Frame(self.measurement_tab)
        record.pack(fill="x", pady=(0, 4))
        self._add_button(record, "Check camera + marker", self.on_preview)
        self._add_button(record, "Record IMU + webcam", self.on_record)
        self.duration_var = tk.StringVar(value="15")
        self.camera_var = tk.StringVar(value="0")
        self.address_var = tk.StringVar(value=DEFAULT_IMU_ADDRESS)
        for label, var, width in (("seconds", self.duration_var, 4),
                                  ("camera index", self.camera_var, 3),
                                  ("IMU address", self.address_var, 18)):
            ttk.Label(record, text=label).pack(side="left", padx=(10, 2))
            ttk.Entry(record, textvariable=var, width=width).pack(side="left")

        options = ttk.Frame(self.measurement_tab)
        options.pack(fill="x", pady=(0, 4))
        ttk.Label(options, text="Sync: IMU acceleration axis").pack(side="left", padx=(4, 2))
        self.axis_var = tk.StringVar(value="x")
        ttk.Combobox(options, textvariable=self.axis_var, values=["x", "y", "z"],
                     width=3, state="readonly").pack(side="left")
        self.mirror_imu_var = tk.BooleanVar(value=False)
        self.mirror_video_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(options, text="flip IMU sign", variable=self.mirror_imu_var).pack(side="left", padx=10)
        ttk.Checkbutton(options, text="flip video x", variable=self.mirror_video_var).pack(side="left")

        self.status_var = tk.StringVar(value="Load an IMU file and a video, or record both.")
        self.status_label = ttk.Label(self.measurement_tab, textvariable=self.status_var, wraplength=1000)
        self.status_label.pack(fill="x", pady=(0, 6))

        self.figure = Figure(figsize=(10, 6.5), tight_layout=True)
        self.ax_acc = self.figure.add_subplot(3, 1, 1)
        self.ax_gyr = self.figure.add_subplot(3, 1, 2, sharex=self.ax_acc)
        self.ax_marker = self.figure.add_subplot(3, 1, 3, sharex=self.ax_acc)
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.measurement_tab)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    # ---- status and worker plumbing -------------------------------------

    def set_status(self, text: str, error: bool = False) -> None:
        self.status_var.set(text)
        self.status_label.configure(foreground="#b00020" if error else "")

    def _poll_jobs(self) -> None:
        """Run functions that worker threads put into the queue (Tk thread only)."""
        try:
            while True:
                self._jobs.get_nowait()()
        except queue.Empty:
            pass
        self.window.after(100, self._poll_jobs)

    def _post(self, fn: Callable[[], None]) -> None:
        self._jobs.put(fn)

    def _post_status(self, text: str, error: bool = False) -> None:
        self._post(lambda: self.set_status(text, error))

    def _set_busy(self, busy: bool) -> None:
        for button in self._buttons:
            button.configure(state="disabled" if busy else "normal")

    def _run_in_thread(self, work: Callable[[], None]) -> None:
        self._set_busy(True)

        def runner() -> None:
            try:
                work()
            finally:
                self._post(lambda: self._set_busy(False))

        threading.Thread(target=runner, daemon=True).start()

    # ---- loading --------------------------------------------------------

    def _ask_file(self, title: str, filetypes) -> str:
        return filedialog.askopenfilename(
            title=title, initialdir=DATA_DIR if os.path.isdir(DATA_DIR) else ".", filetypes=filetypes)

    def on_load_imu(self) -> None:
        path = self._ask_file("Open IMU CSV", [("CSV files", "*.csv"), ("All files", "*.*")])
        if path:
            self.load_imu_path(path)

    def load_imu_path(self, path: str) -> bool:
        """Load an IMU file and redraw. Returns False and shows a message on failure."""
        try:
            imu = load_imu(path)
        except (ValueError, OSError) as err:
            self.set_status(f"IMU file not loaded: {err}", error=True)
            return False
        self.imu = imu
        self._reset_sync()
        self.set_status(f"IMU: {os.path.basename(path)}, {len(imu.t_s)} samples, {imu.t_s[-1]:.1f} s")
        self.redraw()
        return True

    def on_load_video(self) -> None:
        path = self._ask_file("Open video", [("Video", "*.mp4 *.avi *.mov"), ("All files", "*.*")])
        if path:
            self._run_in_thread(lambda: self._track_video(path))

    def _track_video(self, path: str) -> None:
        """Worker thread: track the marker, then hand the result to the Tk thread."""
        def progress(done: int, total: int) -> None:
            self._post_status(f"Tracking marker: frame {done} of {total} ...")
        try:
            track = track_marker(path, on_progress=progress)
        except ValueError as err:
            self._post_status(f"Video not loaded: {err}", error=True)
            return
        self._post(lambda: self._set_track(track))

    def _set_track(self, track: MarkerTrack) -> None:
        self.track = track
        self._reset_sync()
        found = int((~np.isnan(track.x_px)).sum())
        message = (f"Video: {os.path.basename(track.source)}, {len(track.t_s)} frames, "
                   f"{track.fps:.1f} fps, marker found in {found} frames")
        if found == 0:
            message += ". The marker (ArUco 6x6, ID 42) was never seen."
        self.set_status(message, error=(found == 0))
        self.redraw()

    # ---- recording ------------------------------------------------------

    def on_preview(self) -> None:
        try:
            camera_index = int(self.camera_var.get())
        except ValueError:
            self.set_status("Camera index must be a whole number.", error=True)
            return
        self.set_status("Camera preview open: close it with q or Esc.")

        def work() -> None:
            try:
                preview_camera(camera_index)
                self._post_status("Camera preview closed.")
            except ValueError as err:
                self._post_status(f"Camera preview failed: {err}", error=True)

        self._run_in_thread(work)

    def on_record(self) -> None:
        try:
            duration_s = int(self.duration_var.get())
            camera_index = int(self.camera_var.get())
            if duration_s < 3:
                raise ValueError
        except ValueError:
            self.set_status("Seconds must be a whole number of at least 3, camera index a whole number.", error=True)
            return
        address = self.address_var.get().strip().upper()
        self._run_in_thread(lambda: self._record(duration_s, camera_index, address))

    def _record(self, duration_s: int, camera_index: int, address: str) -> None:
        """Worker thread: IMU and webcam record together, then export, track, load."""
        os.makedirs(DATA_DIR, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        video_path = os.path.join(DATA_DIR, f"luge_{stamp}.mp4")
        imu_path = os.path.join(DATA_DIR, f"luge_{stamp}_imu.csv")
        recorder = None
        try:
            recorder = ImuRecorder(address, log=self._post_status)
            recorder.connect()
            self._post_status(f"Recording {duration_s} s: go! (IMU and camera)")
            # The IMU starts when the first video frame has arrived. Sync does not
            # depend on this (it uses the event), it only makes both contain it.
            record_webcam(video_path, duration_s, camera_index,
                          on_started=lambda: recorder.start(duration_s + IMU_MARGIN_S))
            self._post_status("Waiting for the IMU to finish ...")
            recorder.wait_until_stopped(duration_s + IMU_MARGIN_S)
            recorder.export(imu_path)
            self._post_status("Tracking marker in the new video ...")
            track = track_marker(video_path)
        except (ImuRecorderError, ValueError) as err:
            self._post_status(f"Recording failed: {err}", error=True)
            return
        finally:
            if recorder is not None:
                recorder.close()
        self._post(lambda: self._after_record(imu_path, track))

    def _after_record(self, imu_path: str, track: MarkerTrack) -> None:
        if self.load_imu_path(imu_path):
            self._set_track(track)
            self.on_sync()

    # ---- synchronisation ------------------------------------------------

    def _reset_sync(self) -> None:
        self.sync = None
        self.imu_shifted = None

    def on_sync(self) -> None:
        if self.imu is None or self.track is None:
            self.set_status("Load an IMU file and a video first.", error=True)
            return
        try:
            video_event = find_event_video(self.track, mirror_x=self.mirror_video_var.get())
            imu_event = find_event_imu(self.imu, axis=self.axis_var.get(),
                                       mirror=self.mirror_imu_var.get())
        except ValueError as err:
            self._reset_sync()
            self.set_status(f"No sync event found: {err}", error=True)
            self.redraw()
            return
        self.sync = estimate_offset(video_event, imu_event)
        self.imu_shifted = shift_imu(self.imu, self.sync)
        self.set_status(
            f"Synchronised: event at {video_event.t_s:.2f} s in the video, "
            f"{imu_event.t_s:.2f} s in the IMU, IMU shifted by {self.sync.offset_s:+.2f} s."
        )
        self.redraw()

    # ---- plotting -------------------------------------------------------

    def redraw(self) -> None:
        for ax in (self.ax_acc, self.ax_gyr, self.ax_marker):
            ax.clear()

        imu = self.imu_shifted or self.imu          # shifted copy once synchronised
        if imu is not None:
            for k, axis in enumerate("xyz"):
                self.ax_acc.plot(imu.t_s, imu.acc[:, k], label=axis, linewidth=0.9)
                self.ax_gyr.plot(imu.t_s, imu.gyr[:, k], label=axis, linewidth=0.9)
            self.ax_acc.legend(loc="upper right", ncol=3, fontsize=8)
        else:
            self.ax_acc.text(0.5, 0.5, "no IMU data", ha="center", va="center", transform=self.ax_acc.transAxes)

        if self.track is not None:
            self.ax_marker.plot(self.track.t_s, self.track.x_px, label="x", linewidth=0.9)
            self.ax_marker.plot(self.track.t_s, self.track.y_px, label="y", linewidth=0.9)
            self.ax_marker.legend(loc="upper right", ncol=2, fontsize=8)
        else:
            self.ax_marker.text(0.5, 0.5, "no video data", ha="center", va="center",
                                transform=self.ax_marker.transAxes)

        if self.sync is not None:
            for ax in (self.ax_acc, self.ax_gyr, self.ax_marker):
                ax.axvline(self.sync.video_event.t_s, color="#bb3e03", linestyle="--", linewidth=1.2)

        self.ax_acc.set_ylabel(f"acceleration [{imu.acc_unit if imu else '?'}]")
        self.ax_gyr.set_ylabel(f"angular rate [{imu.gyr_unit if imu else '?'}]")
        self.ax_marker.set_ylabel("marker [px]")
        self.ax_marker.set_xlabel("time on the video clock [s]" if self.sync else "time [s]")
        self.canvas.draw_idle()


def run_app() -> None:
    window = tk.Tk()
    App(window)
    window.mainloop()
