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

import json
import os
import queue
import re
import shutil
import threading
import time
import tkinter as tk
from typing import Callable
from tkinter import filedialog, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from ..io.bundle import is_bundle, load_bundle, save_bundle
from ..io.imu_csv import load_imu
from ..imu.processing import linear_acc_xz, pitch_deg
from ..models import Annotation, ImuRecording, MarkerTrack, Recording, SyncResult
from ..record.imu_recorder import DEFAULT_IMU_ADDRESS, RECORDING_RATE_HZ, ImuRecorder, ImuRecorderError
from ..record.webcam import preview_camera, record_webcam
from ..sync.estimate import check_sync, estimate_offset, manual_sync, shift_imu
from ..sync.events import (find_event_imu, find_event_video,
                           find_still_event_imu, find_still_event_video)
from .analysis import AnalysisTab
from ..vision.tracker import DEFAULT_MARKER_ID, find_marker_centre, make_detector, track_marker

DATA_DIR = "data"
ADDRESS_FILE = os.path.join(DATA_DIR, "imu_addresses.json")   # per machine, not in git
COUNTDOWN_S = 3
HOLD_STILL_S = 2     # after REC starts: sled, marker and IMU stand completely still (sync event)
GO_SHOWN_S = 1       # "GO" is shown this long after the still phase
IMU_MARGIN_S = 2     # IMU records a bit longer than the video so both contain the event


def load_imus(path: str = ADDRESS_FILE) -> list[tuple[str, str]]:
    """Saved IMUs as (address, name), most recently used first. Never empty, never raises.
    The file holds a list of {"address", "name"}; plain address strings (older
    files) are read as unnamed."""
    found: list[tuple[str, str]] = []
    try:
        with open(path, encoding="utf-8") as f:
            for item in json.load(f):
                if isinstance(item, str) and item:
                    found.append((item, ""))
                elif isinstance(item, dict) and isinstance(item.get("address"), str) and item["address"]:
                    found.append((item["address"], str(item.get("name") or "")))
    except (OSError, ValueError, TypeError):
        found = []
    return found or [(DEFAULT_IMU_ADDRESS, "")]


def load_addresses(path: str = ADDRESS_FILE) -> list[str]:
    return [a for a, _ in load_imus(path)]


def remember_imu(address: str, name: str = "", path: str = ADDRESS_FILE) -> list[tuple[str, str]]:
    """Put address first in the saved list (no duplicates) and attach name to it.
    An empty name keeps the name saved earlier for that address."""
    old = dict(load_imus(path))
    imus = [(address, name.strip() or old.get(address, ""))]
    imus += [(a, n) for a, n in load_imus(path) if a != address]
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump([{"address": a, "name": n} for a, n in imus], f, indent=1)
    except OSError:
        pass                       # remembering is a convenience, never an error
    return imus


def list_recordings(data_dir: str = DATA_DIR) -> list[tuple[str, str, str]]:
    """Earlier recordings as (name, video_path, imu_path), newest first.
    A recording is a folder data/<name>/ holding <name>.mp4 and <name>_imu.csv."""
    found = []
    try:
        names = os.listdir(data_dir)
    except OSError:
        return []
    for name in names:
        folder = os.path.join(data_dir, name)
        video, imu = os.path.join(folder, f"{name}.mp4"), os.path.join(folder, f"{name}_imu.csv")
        if os.path.isfile(video) and os.path.isfile(imu):
            found.append((os.path.getmtime(imu), name, video, imu))
    return [(n, v, i) for _, n, v, i in sorted(found, reverse=True)]


class App:
    def __init__(self, window: tk.Tk) -> None:
        self.window = window
        self.imu: ImuRecording | None = None
        self.track: MarkerTrack | None = None
        self.sync: SyncResult | None = None
        self.imu_shifted: ImuRecording | None = None
        self.imu_path = ""                 # raw files of what is loaded (needed to save a bundle)
        self.annotations: list[Annotation] = []
        self.meta: dict = {}               # notes kept with a bundle (marker size, operator ...)
        self.recording_name = ""
        self._manual_video_t: float | None = None   # step 1 of a manual sync (click in the marker plot)
        self._manual_on = False
        self._jobs: queue.Queue[Callable[[], None]] = queue.Queue()
        self._buttons: list[ttk.Button] = []
        self._latest_frame: np.ndarray | None = None   # written by the recording thread
        self._live_on = False
        self._live_photo = None                         # keeps the Tk image alive

        window.title("Luge Start")
        window.geometry("1350x850")

        notebook = ttk.Notebook(window)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)
        self.measurement_tab = ttk.Frame(notebook)
        analysis_frame = ttk.Frame(notebook)
        notebook.add(self.measurement_tab, text="Measurement")
        notebook.add(analysis_frame, text="Analysis")

        self._build_measurement_tab()
        self.analysis = AnalysisTab(analysis_frame, self)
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
        self._add_button(files, "Open previous recording", self.on_open_recording)
        self._add_button(files, "Load IMU file", self.on_load_imu)
        self._add_button(files, "Load video", self.on_load_video)
        self._add_button(files, "Synchronise", self.on_sync)
        self._add_button(files, "Manual sync", self.on_manual_sync)
        self._add_button(files, "Open bundle", self.on_open_bundle)
        self._add_button(files, "Save bundle", self.on_save_bundle)

        record = ttk.Frame(self.measurement_tab)
        record.pack(fill="x", pady=(0, 4))
        self._add_button(record, "Check camera + marker", self.on_preview)
        self._add_button(record, "Record IMU + webcam", self.on_record)
        self.duration_var = tk.StringVar(value="15")
        self.camera_var = tk.StringVar(value="0")
        self.imus = load_imus()
        self.addresses = [a for a, _ in self.imus]
        self.address_var = tk.StringVar(value=self.imus[0][0])
        self.imu_name_var = tk.StringVar(value=self.imus[0][1])
        for label, var, width in (("seconds", self.duration_var, 4),
                                  ("camera index", self.camera_var, 3)):
            ttk.Label(record, text=label).pack(side="left", padx=(10, 2))
            ttk.Entry(record, textvariable=var, width=width).pack(side="left")
        ttk.Label(record, text="IMU address").pack(side="left", padx=(10, 2))
        # Editable dropdown: pick an earlier sensor or type a new address.
        self.address_box = ttk.Combobox(record, textvariable=self.address_var,
                                        values=self._imu_labels(), width=32)
        self.address_box.pack(side="left")
        self.address_box.bind("<<ComboboxSelected>>", self._on_imu_picked)
        self.address_var.trace_add("write", lambda *_: self._fill_imu_name())
        ttk.Label(record, text="name").pack(side="left", padx=(10, 2))
        ttk.Entry(record, textvariable=self.imu_name_var, width=10).pack(side="left")

        naming = ttk.Frame(self.measurement_tab)
        naming.pack(fill="x", pady=(0, 4))
        ttk.Label(naming, text="Recording name").pack(side="left", padx=(4, 2))
        self.name_var = tk.StringVar(value="")
        ttk.Entry(naming, textvariable=self.name_var, width=24).pack(side="left")
        ttk.Label(naming, text="(saved to data/<name>/ with video + IMU csv)").pack(side="left", padx=6)
        self.fast_shutter_var = tk.BooleanVar(value=False)   # off: auto exposure is brighter
        ttk.Checkbutton(naming, text="short exposure (less blur)",
                        variable=self.fast_shutter_var).pack(side="left", padx=10)
        ttk.Label(naming, text="exposure").pack(side="left", padx=(4, 2))
        self.exposure_var = tk.StringVar(value="-5")
        ttk.Entry(naming, textvariable=self.exposure_var, width=4).pack(side="left")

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

        self.badge = tk.Label(self.measurement_tab, text="Sync: not done", anchor="w",
                              padx=8, pady=2, bg="#e0e0e0", fg="black")
        self.badge.pack(fill="x", pady=(0, 4))

        self.live_label = ttk.Label(self.measurement_tab, anchor="center")   # shown while recording
        self.figure = Figure(figsize=(10, 7.5), tight_layout=True)
        self.ax_acc = self.figure.add_subplot(5, 1, 1)
        self.ax_gyr = self.figure.add_subplot(5, 1, 2, sharex=self.ax_acc)
        self.ax_lin = self.figure.add_subplot(5, 1, 3, sharex=self.ax_acc)
        self.ax_alpha = self.figure.add_subplot(5, 1, 4, sharex=self.ax_acc)
        self.ax_marker = self.figure.add_subplot(5, 1, 5, sharex=self.ax_acc)
        self.ax_omega = self.ax_alpha.twinx()
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.measurement_tab)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.canvas.mpl_connect("button_press_event", self._on_plot_click)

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

    def on_open_recording(self) -> None:
        """Pick an earlier recording from data/ and load its IMU + video, then synchronise."""
        recordings = list_recordings()
        if not recordings:
            self.set_status(f"No recordings found in {DATA_DIR}/ (expected <name>/<name>.mp4 + <name>_imu.csv).",
                            error=True)
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("Open previous recording")
        dialog.transient(self.window)
        dialog.geometry("360x320")
        listbox = tk.Listbox(dialog, exportselection=False)
        listbox.pack(fill="both", expand=True, padx=8, pady=8)
        for name, _, _ in recordings:
            listbox.insert("end", name)
        listbox.selection_set(0)

        def choose(_event=None) -> None:
            selection = listbox.curselection()
            if not selection:
                return
            _, video, imu = recordings[selection[0]]
            dialog.destroy()
            self._open_recording(video, imu)

        listbox.bind("<Double-Button-1>", choose)
        ttk.Button(dialog, text="Open", command=choose).pack(pady=(0, 8))
        dialog.grab_set()

    def _open_recording(self, video_path: str, imu_path: str) -> None:
        self.annotations, self.meta = [], {}
        self.recording_name = os.path.basename(os.path.dirname(video_path))
        if not self.load_imu_path(imu_path):
            return

        def work() -> None:
            def progress(done: int, total: int) -> None:
                self._post_status(f"Tracking marker: frame {done} of {total} ...")
            try:
                track = track_marker(video_path, on_progress=progress)
            except ValueError as err:
                self._post_status(f"Video not loaded: {err}", error=True)
                return
            self._post(lambda: (self._set_track(track), self.on_sync()))

        self._run_in_thread(work)

    # ---- bundles (save / open one self-describing folder) ----------------

    def on_save_bundle(self) -> None:
        if self.imu is None or self.track is None:
            self.set_status("Nothing to save: load an IMU file and a video first.", error=True)
            return
        name = self.recording_name or os.path.splitext(os.path.basename(self.track.source))[0]
        folder = filedialog.asksaveasfilename(
            title="Save bundle as (a folder with this name is created)",
            initialdir=DATA_DIR if os.path.isdir(DATA_DIR) else ".", initialfile=name + "_bundle")
        if not folder:
            return
        meta = dict(self.meta)
        size_mm = self.analysis.marker_size_mm
        if size_mm:
            meta["marker_size_mm"] = size_mm
        else:
            meta.pop("marker_size_mm", None)
        rec = Recording(name=name, video_path=self.track.source, imu_path=self.imu_path,
                        imu=self.imu, track=self.track, sync=self.sync, annotations=self.annotations, meta=meta)
        try:
            save_bundle(rec, folder)
        except (ValueError, OSError) as err:
            self.set_status(f"Not saved: {err}", error=True)
            return
        self.set_status(f"Saved bundle to {folder}")

    def on_open_bundle(self) -> None:
        folder = filedialog.askdirectory(title="Open bundle folder",
                                         initialdir=DATA_DIR if os.path.isdir(DATA_DIR) else ".")
        if folder:
            self.open_bundle_path(folder)

    def open_bundle_path(self, folder: str) -> bool:
        """Load a bundle folder and redraw. Returns False and shows a message on failure."""
        if not is_bundle(folder):
            self.set_status(f"{folder} is not a bundle (no meta.json). "
                            "Use 'Open previous recording' for plain recordings.", error=True)
            return False
        try:
            rec = load_bundle(folder)
        except (ValueError, OSError, KeyError) as err:
            self.set_status(f"Bundle not opened: {err}", error=True)
            return False
        self.imu, self.imu_path, self.track = rec.imu, rec.imu_path, rec.track
        self.annotations, self.recording_name = rec.annotations, rec.name
        self.sync, self.meta = rec.sync, rec.meta
        self.analysis.set_marker_size(rec.meta.get("marker_size_mm"))
        self.imu_shifted = shift_imu(rec.imu, rec.sync) if rec.sync else None
        text = f"Opened bundle {rec.name}"
        if rec.sync:
            text += f", sync from file: offset {rec.sync.offset_s:+.2f} s, {rec.sync.quality}"
        if rec.track is None:
            text += ". No cached tracking in this bundle."
        self.set_status(text)
        self.redraw()
        return True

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
        self.imu_path = path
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

    def _imu_labels(self) -> list[str]:
        """Dropdown entries: 'Name  (ADDRESS)' for named IMUs, the bare address otherwise."""
        return [f"{n}  ({a})" if n else a for a, n in self.imus]

    def _on_imu_picked(self, _event=None) -> None:
        """A dropdown entry was chosen: put the plain address in the field (name follows)."""
        index = self.address_box.current()
        if 0 <= index < len(self.imus):
            self.address_var.set(self.imus[index][0])

    def _fill_imu_name(self) -> None:
        """Show the saved name when a known address is picked or typed."""
        known = dict(self.imus)
        address = self.address_var.get().strip().upper()
        if address in known:
            self.imu_name_var.set(known[address])

    def _remember_address(self, address: str, name: str) -> None:
        """Move a successfully connected IMU to the top of the saved list, with its name."""
        self.imus = remember_imu(address, name)
        self.addresses = [a for a, _ in self.imus]
        self.address_box.configure(values=self._imu_labels())
        self.imu_name_var.set(self.imus[0][1])

    def _exposure(self) -> float:
        return float(self.exposure_var.get().replace(",", "."))

    def on_preview(self) -> None:
        try:
            camera_index = int(self.camera_var.get())
            exposure = self._exposure()
        except ValueError:
            self.set_status("Camera index must be a whole number, exposure a number (e.g. -6).", error=True)
            return
        short = self.fast_shutter_var.get()
        self.set_status("Camera preview open: close it with q or Esc.")

        def work() -> None:
            try:
                preview_camera(camera_index, short_exposure=short, exposure=exposure)
                self._post_status("Camera preview closed.")
            except ValueError as err:
                self._post_status(f"Camera preview failed: {err}", error=True)

        self._run_in_thread(work)

    def on_record(self) -> None:
        try:
            duration_s = int(self.duration_var.get())
            camera_index = int(self.camera_var.get())
            exposure = self._exposure()
            if duration_s < 3:
                raise ValueError
        except ValueError:
            self.set_status("Seconds must be a whole number of at least 3, camera index a whole number, "
                            "exposure a number.", error=True)
            return
        address = self.address_var.get().strip().upper()
        imu_name = self.imu_name_var.get().strip()
        short = self.fast_shutter_var.get()
        folder, name = self._recording_folder(self.name_var.get())
        self._show_live(True)
        self._run_in_thread(lambda: self._record(duration_s, camera_index, address, imu_name, folder, name,
                                                 short, exposure))

    @staticmethod
    def _recording_folder(raw_name: str) -> tuple[str, str]:
        """data/<name>/ (name made safe for file names; _2, _3 ... if it already exists)."""
        name = re.sub(r"[^\w\-]+", "_", raw_name.strip()).strip("_") or "luge_" + time.strftime("%Y%m%d_%H%M%S")
        folder, n = os.path.join(DATA_DIR, name), 2
        while os.path.exists(folder):
            folder, n = os.path.join(DATA_DIR, f"{name}_{n}"), n + 1
        return folder, os.path.basename(folder)

    # ---- live view ------------------------------------------------------

    def _show_live(self, show: bool) -> None:
        self._latest_frame = None
        self._live_on = show
        if show:
            self.live_label.pack(before=self.canvas.get_tk_widget(), pady=(0, 4))
            self._update_live()
        else:
            self.live_label.pack_forget()

    def _update_live(self) -> None:
        """Tk thread: show the newest frame from the recording thread (~30 per second)."""
        if not self._live_on:
            return
        frame = self._latest_frame
        if frame is not None:
            height, width = frame.shape[:2]
            scale = 480 / height
            small = cv2.resize(frame, (int(width * scale), 480))
            self._live_photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB)))
            self.live_label.configure(image=self._live_photo)
        self.window.after(33, self._update_live)

    def _make_live_overlay(self, duration_s: int):
        """Returns the on_frame callback: draws status / countdown / REC onto a copy of the frame."""
        detector = make_detector()
        font = cv2.FONT_HERSHEY_SIMPLEX

        def on_frame(frame: np.ndarray, phase: str, value: float) -> None:
            shown = frame.copy()
            height, width = shown.shape[:2]
            if phase == "rec":
                cv2.circle(shown, (30, 30), 12, (0, 0, 255), -1)
                cv2.putText(shown, f"REC {value:4.1f} / {duration_s} s", (52, 42), font, 1.0, (0, 0, 255), 3)
                if value < HOLD_STILL_S:
                    cv2.rectangle(shown, (0, height - 90), (width, height), (0, 0, 0), -1)
                    cv2.putText(shown, f"HOLD STILL  {HOLD_STILL_S - value:.1f}", (20, height - 30), font, 1.5,
                                (0, 215, 255), 4)
                elif value < HOLD_STILL_S + GO_SHOWN_S:
                    cv2.rectangle(shown, (0, height - 90), (width, height), (0, 0, 0), -1)
                    cv2.putText(shown, "GO!", (20, height - 30), font, 1.8, (0, 220, 0), 5)
            else:
                centre = find_marker_centre(detector, frame, DEFAULT_MARKER_ID, thorough=False)
                if centre:
                    cv2.circle(shown, (int(centre[0]), int(centre[1])), 14, (0, 255, 0), 3)
                    text, colour = "marker OK", (0, 220, 0)
                else:
                    text, colour = "marker NOT found", (0, 0, 255)
                cv2.putText(shown, text, (20, 42), font, 1.0, colour, 3)
                if float(shown.mean()) < 50:
                    cv2.putText(shown, "image too dark: more light or untick short exposure", (20, 82),
                                font, 0.9, (0, 0, 255), 2)
                if phase == "wait":
                    cv2.putText(shown, "Connecting to IMU ... get in position", (20, height - 25), font, 1.0,
                                (0, 215, 255), 3)
                else:
                    cv2.putText(shown, "Marker in view, then hold completely still after 0",
                                (20, height - 25), font, 0.9, (0, 215, 255), 2)
                    digit = str(int(np.ceil(value)))
                    (tw, th), _ = cv2.getTextSize(digit, font, 10, 20)
                    cv2.putText(shown, digit, ((width - tw) // 2, (height + th) // 2), font, 10,
                                (0, 215, 255), 20)
            self._latest_frame = shown

        return on_frame

    def _record(self, duration_s: int, camera_index: int, address: str, imu_name: str, folder: str, name: str,
                short_exposure: bool, exposure: float) -> None:
        """Worker thread: camera live view + IMU connect, 3-2-1, then IMU and webcam record
        together, then export, track, load."""
        folder_is_new = not os.path.exists(folder)
        os.makedirs(folder, exist_ok=True)
        video_path = os.path.join(folder, f"{name}.mp4")
        imu_path = os.path.join(folder, f"{name}_imu.csv")
        recorder = None
        ready, abort = threading.Event(), threading.Event()
        connect_error: list[Exception] = []
        failed = False

        def connect() -> None:
            try:
                recorder.connect()
                self._post(lambda: self._remember_address(address, imu_name))   # only addresses that worked
            except Exception as err:          # shown in the status line, see below
                connect_error.append(err)
                abort.set()
            finally:
                ready.set()

        try:
            recorder = ImuRecorder(address, log=self._post_status)
            self._post_status("Camera live. Connecting to the IMU ...")
            threading.Thread(target=connect, daemon=True).start()
            # The IMU starts when the first video frame has arrived. Sync does not
            # depend on this (it uses the event), it only makes both contain it.
            try:
                record_webcam(video_path, duration_s, camera_index,
                              on_started=lambda: recorder.start(duration_s + IMU_MARGIN_S),
                              on_frame=self._make_live_overlay(duration_s),
                              short_exposure=short_exposure, exposure=exposure,
                              ready=ready, abort=abort, countdown_s=COUNTDOWN_S)
            except ValueError:
                if connect_error:
                    raise connect_error[0]
                raise
            self._post(lambda: self._show_live(False))
            self._post_status("Waiting for the IMU to finish ...")
            recorder.wait_until_stopped(duration_s + IMU_MARGIN_S)
            recorder.export(imu_path, expected_samples=(duration_s + IMU_MARGIN_S) * RECORDING_RATE_HZ)
            self._post_status("Tracking marker in the new video ...")
            track = track_marker(video_path)
        except (ImuRecorderError, ValueError) as err:
            self._post(lambda: self._show_live(False))
            self._post_status(f"Recording failed: {err}", error=True)
            failed = True
            return
        finally:
            ready.set()
            if recorder is not None:
                recorder.close()
            # A take without IMU data is useless: do not leave an empty or half-written folder.
            if failed and folder_is_new and not os.path.exists(imu_path):
                shutil.rmtree(folder, ignore_errors=True)
        self._post(lambda: self._after_record(imu_path, track, folder))

    def _after_record(self, imu_path: str, track: MarkerTrack, folder: str) -> None:
        if self.load_imu_path(imu_path):
            self._set_track(track)
            self.on_sync()
            self.status_var.set(f"{self.status_var.get()}  Saved in {folder}")

    # ---- synchronisation ------------------------------------------------

    def _reset_sync(self) -> None:
        self.sync = None
        self.imu_shifted = None

    def _quality_text(self) -> str:
        return f"Sync quality: {self.sync.quality.upper()} ({self.sync.note})."

    @staticmethod
    def _try_both(find, mirror: bool):
        """find(mirror) with the user's choice, then with the opposite. Returns (event, flipped)."""
        try:
            return find(mirror), False
        except ValueError as first:
            try:
                return find(not mirror), True
            except ValueError:
                raise first

    def _still_events(self):
        """Movement start (else stop) seen in both signals, or None. Needs no full start."""
        for edge in ("onset", "settle"):
            try:
                return (find_still_event_video(self.track, edge),
                        find_still_event_imu(self.imu, edge))
            except ValueError:
                continue
        return None

    def on_sync(self) -> None:
        if self.imu is None or self.track is None:
            self.set_status("Load an IMU file and a video first.", error=True)
            return
        notes = []
        try:
            video_event, flipped_video = self._try_both(
                lambda m: find_event_video(self.track, mirror_x=m), self.mirror_video_var.get())
            imu_event, flipped_imu = self._try_both(
                lambda m: find_event_imu(self.imu, axis=self.axis_var.get(), mirror=m),
                self.mirror_imu_var.get())
        except ValueError as err:
            still = self._still_events()      # fallback: movement start / stop
            if still is not None:
                video_event, imu_event = still
                self.sync = check_sync(estimate_offset(video_event, imu_event), self.track, self.imu)
                self.imu_shifted = shift_imu(self.imu, self.sync)
                self.set_status(
                    f"Fallback sync on '{video_event.label}' (no max-extension event: {err}). "
                    f"IMU shifted by {self.sync.offset_s:+.2f} s. {self._quality_text()}",
                    error=self.sync.quality == "doubtful")
                self.redraw()
                return
            self._reset_sync()
            self.set_status(f"No sync event found (tried both directions): {err}. "
                            "Was the whole start in view and is the marker tracked? "
                            "Check the marker plot.", error=True)
            self.redraw()
            return
        if flipped_video:
            notes.append("video x direction flipped automatically")
        if flipped_imu:
            notes.append("IMU sign flipped automatically")
        self.sync = check_sync(estimate_offset(video_event, imu_event), self.track, self.imu)
        self.imu_shifted = shift_imu(self.imu, self.sync)
        self.set_status(
            f"Synchronised: event at {video_event.t_s:.2f} s in the video, "
            f"{imu_event.t_s:.2f} s in the IMU, IMU shifted by {self.sync.offset_s:+.2f} s. "
            + self._quality_text()
            + (f" ({'; '.join(notes)})" if notes else ""),
            error=self.sync.quality == "doubtful",
        )
        self.redraw()

    # ---- manual sync ----------------------------------------------------

    def on_manual_sync(self) -> None:
        """Start (or cancel) picking the same landmark in the marker plot and an IMU plot."""
        if self.imu is None or self.track is None:
            self.set_status("Load an IMU file and a video first.", error=True)
            return
        self._manual_on = not self._manual_on
        self._manual_video_t = None
        if self._manual_on:
            self.set_status("Manual sync, step 1: click the landmark (e.g. the turning point at "
                            "maximum extension) in the bottom marker plot. Click the button again to cancel.")
        else:
            self.set_status("Manual sync cancelled.")

    def _on_plot_click(self, event) -> None:
        if not self._manual_on or event.inaxes is None or event.xdata is None:
            return
        if self._manual_video_t is None:
            if event.inaxes is not self.ax_marker:
                self.set_status("Step 1: click in the bottom marker plot (video clock).", error=True)
                return
            self._manual_video_t = float(event.xdata)
            self.set_status(f"Step 2: video landmark at {self._manual_video_t:.2f} s. Now click the same "
                            "moment in one of the IMU plots above.")
            return
        if event.inaxes is self.ax_omega:
            pass                                    # twin axis shares the alpha plot's time axis
        elif event.inaxes is self.ax_marker:
            self.set_status("Step 2: click the same moment in an IMU plot (not the marker plot).", error=True)
            return
        # The IMU plots show the shifted clock once synchronised; the sync needs the raw IMU clock.
        shown_offset = self.sync.offset_s if self.imu_shifted is not None and self.sync is not None else 0.0
        imu_t = float(event.xdata) - shown_offset
        self.sync = manual_sync(self._manual_video_t, imu_t, self.track, self.imu)
        self.imu_shifted = shift_imu(self.imu, self.sync)
        self._manual_on = False
        self._manual_video_t = None
        self.set_status(f"Manual sync: IMU shifted by {self.sync.offset_s:+.2f} s. {self._quality_text()}")
        self.redraw()

    # ---- plotting -------------------------------------------------------

    def _update_badge(self) -> None:
        if self.sync is None:
            self.badge.configure(text="Sync: not done", bg="#e0e0e0", fg="black")
        elif self.sync.quality == "manual":
            self.badge.configure(text=f"Sync MANUAL: offset {self.sync.offset_s:+.3f} s ({self.sync.note})",
                                 bg="#1565c0", fg="white")
        elif self.sync.quality == "good":
            self.badge.configure(text=f"Sync GOOD: offset {self.sync.offset_s:+.3f} s ({self.sync.note})",
                                 bg="#2e7d32", fg="white")
        else:
            self.badge.configure(text=f"Sync DOUBTFUL: offset {self.sync.offset_s:+.3f} s ({self.sync.note})",
                                 bg="#f9a825", fg="black")

    def _plot_alpha_omega(self, imu: ImuRecording) -> None:
        """M1: x-z acceleration (gravity removed) and angular rate omega; pitch alpha as an extra."""
        alpha = pitch_deg(imu)
        lin = linear_acc_xz(imu, alpha)
        self.ax_lin.plot(imu.t_s, lin[:, 0], label="a_x", linewidth=0.9)
        self.ax_lin.plot(imu.t_s, lin[:, 1], label="a_z", linewidth=0.9)
        self.ax_lin.legend(loc="upper right", ncol=2, fontsize=8)
        self.ax_lin.set_ylabel(f"a x-z, no g [{imu.acc_unit}]")
        self.ax_alpha.plot(imu.t_s, alpha, color="#005f73", linewidth=1.0, label="alpha (pitch)")
        self.ax_omega.plot(imu.t_s, imu.gyr[:, 1], color="#ae2012", linewidth=0.8, alpha=0.8,
                           label="omega (gyro y)")
        self.ax_alpha.set_ylabel("alpha [deg]", color="#005f73")
        self.ax_omega.set_ylabel(f"omega [{imu.gyr_unit}]", color="#ae2012")

    def redraw(self) -> None:
        for ax in (self.ax_acc, self.ax_gyr, self.ax_lin, self.ax_alpha, self.ax_omega, self.ax_marker):
            ax.clear()
        self._update_badge()

        imu = self.imu_shifted or self.imu          # shifted copy once synchronised
        if imu is not None:
            for k, axis in enumerate("xyz"):
                self.ax_acc.plot(imu.t_s, imu.acc[:, k], label=axis, linewidth=0.9)
                self.ax_gyr.plot(imu.t_s, imu.gyr[:, k], label=axis, linewidth=0.9)
            self.ax_acc.legend(loc="upper right", ncol=3, fontsize=8)
            self._plot_alpha_omega(imu)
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
            for ax in (self.ax_acc, self.ax_gyr, self.ax_lin, self.ax_alpha, self.ax_marker):
                ax.axvline(self.sync.video_event.t_s, color="#bb3e03", linestyle="--", linewidth=1.2)

        self.ax_acc.set_ylabel(f"acceleration [{imu.acc_unit if imu else '?'}]")
        self.ax_gyr.set_ylabel(f"angular rate [{imu.gyr_unit if imu else '?'}]")
        self.ax_marker.set_ylabel("marker [px]")
        self.ax_marker.set_xlabel("time on the video clock [s]" if self.sync else "time [s]")
        self.canvas.draw_idle()
        self.analysis.refresh()


def run_app(bundle_folder: str | None = None) -> None:
    """Open the window; if `bundle_folder` is given, open that bundle first (used by run.bat)."""
    window = tk.Tk()
    app = App(window)
    if bundle_folder:
        app.open_bundle_path(bundle_folder)
    window.mainloop()
