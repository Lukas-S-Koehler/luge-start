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

import dataclasses

import json
import os
import queue
import re
import shutil
import threading
import time
import tkinter as tk
from typing import Callable
from tkinter import filedialog, messagebox, simpledialog, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from ..io.bundle import is_bundle, load_bundle, save_bundle
from ..io.imu_csv import load_imu
from ..imu.processing import gyro_bias, linear_acc_xz, pitch_deg, sled_rotation, to_sled_frame
from ..models import Annotation, ImuRecording, MarkerTrack, Recording, SyncResult
from ..record.imu_recorder import DEFAULT_IMU_ADDRESS, RECORDING_RATE_HZ, ImuRecorder, ImuRecorderError
from ..record.webcam import preview_camera, record_webcam
from ..sync.marks import AUTO, auto_marks
from ..sync.estimate import check_sync, estimate_offset, manual_sync, shift_imu
from ..sync.xcorr import forward_axis, travel_sign, xcorr_sync
from ..analysis.kinematics import metres_per_px, sled_frame_xy
from ..analysis.summary import push_phase
from ..sync.events import (find_event_imu, find_event_video,
                           find_still_event_imu, find_still_event_video)
from .analysis import AnalysisTab
from .plotting import (COLOUR, draw_lines, legend, draw_phase_strip, fit_limits, plot_signal, shade_lost, shade_phases,
                       start_phases, style_axis, sync_badge)
from .video_panel import VideoPanel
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


def _longest_gap_s(seen: np.ndarray, fps: float) -> float:
    """Longest run of frames without the marker, in seconds (seen: True where it was found)."""
    longest = run = 0
    for found in seen:
        run = 0 if found else run + 1
        longest = max(longest, run)
    return longest / fps


def list_bundles(data_dir: str = DATA_DIR) -> list[tuple[str, str]]:
    """Saved bundles in data/ as (name, folder), newest first (a bundle folder holds meta.json)."""
    found = []
    try:
        names = os.listdir(data_dir)
    except OSError:
        return []
    for name in names:
        folder = os.path.join(data_dir, name)
        if os.path.isdir(folder) and is_bundle(folder):
            found.append((os.path.getmtime(os.path.join(folder, "meta.json")), name, folder))
    return [(n, f) for _, n, f in sorted(found, reverse=True)]


def find_recording_files(folder: str) -> tuple[str, str] | None:
    """(video, imu csv) of a plain recording folder, or None. Takes <name>.mp4 + <name>_imu.csv,
    else the only .mp4 and the only .csv in the folder."""
    try:
        files = sorted(os.listdir(folder))
    except OSError:
        return None
    name = os.path.basename(os.path.normpath(folder))
    if f"{name}.mp4" in files and f"{name}_imu.csv" in files:
        return os.path.join(folder, f"{name}.mp4"), os.path.join(folder, f"{name}_imu.csv")
    videos = [f for f in files if f.lower().endswith((".mp4", ".avi", ".mov"))]
    csvs = [f for f in files if f.lower().endswith(".csv") and not f.endswith(".times.csv")]
    if len(videos) == 1 and len(csvs) == 1:
        return os.path.join(folder, videos[0]), os.path.join(folder, csvs[0])
    return None


def safe_name(raw: str) -> str:
    """A name usable as a folder name: letters, digits, _ and - only."""
    return re.sub(r"[^\w\-]+", "_", raw.strip()).strip("_")



def _plot_caption(ax, text: str) -> None:
    """Small grey caption in the top-left corner: what this plot is, for a first-time viewer."""
    ax.text(0.005, 0.97, text, transform=ax.transAxes, fontsize=8, color="#444", ha="left", va="top",
            bbox=dict(facecolor="white", edgecolor="none", alpha=0.6, pad=1))

class App:
    def __init__(self, window: tk.Tk) -> None:
        self.window = window
        self.imu: ImuRecording | None = None
        self.imu_to_sled = np.eye(3)            # raw sensor axes -> sled axes (x forward), see imu.processing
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
        self._buttons: list[tuple[ttk.Button, bool]] = []   # (button, needs video + IMU loaded)
        self._busy = False
        self._latest_frame: np.ndarray | None = None   # written by the recording thread
        self._live_on = False
        self._live_photo = None                         # keeps the Tk image alive

        window.title("Luge Start")
        window.geometry("1350x900")
        window.minsize(1100, 700)
        # "Fill screen": the window is sized to the whole screen on its own desktop. macOS's own
        # full screen (green button) moves the app to a separate Space, and Tk shrank the window
        # when switching back; a screen-sized normal window is not touched by desktop switches.
        # The app starts that way; the button in the Recording row toggles it.
        self._filled = False
        window.bind("<Map>", self._keep_filled)
        window.bind("<FocusIn>", self._keep_filled)
        window.after(50, lambda: self.fill_screen(True))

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

    # ---- full screen ----------------------------------------------------

    def fill_screen(self, on: bool | None = None) -> None:
        """Size the window to the whole screen (on) or back to the default size (off)."""
        self._filled = (not self._filled) if on is None else on
        if self._filled:
            # macOS: leave room for the menu bar and the window's title bar (about 70 px).
            margin = 70 if self.window.tk.call("tk", "windowingsystem") == "aqua" else 0
            self.window.geometry(f"{self.window.winfo_screenwidth()}x{self.window.winfo_screenheight() - margin}+0+0")
        else:
            self.window.geometry("1350x900+40+40")
        if hasattr(self, "fill_button"):
            self.fill_button.configure(text="Normal size" if self._filled else "Fill screen")

    def _keep_filled(self, event) -> None:
        """Back from another desktop: if the window was shrunk, size it to the screen again."""
        if event.widget is not self.window or not self._filled:
            return
        def check() -> None:
            if self._filled and self.window.winfo_width() < self.window.winfo_screenwidth() - 20:
                self.fill_screen(True)
        self.window.after(200, check)

    # ---- layout ---------------------------------------------------------

    def _add_button(self, parent, text: str, command, needs_data: bool = False) -> ttk.Button:
        """needs_data: the button only works with a video and an IMU file loaded, so it stays grey until then."""
        button = ttk.Button(parent, text=text, command=command)
        button.pack(side="left", padx=3, pady=2)
        self._buttons.append((button, needs_data))
        return button

    def _update_buttons(self) -> None:
        ready = self.imu is not None and self.track is not None
        for button, needs_data in self._buttons:
            disabled = self._busy or (needs_data and not ready)
            button.configure(state="disabled" if disabled else "normal")

    def _build_measurement_tab(self) -> None:
        tab = self.measurement_tab

        # Group 1: what is open, and getting data in and out.
        data = ttk.LabelFrame(tab, text="Recording")
        data.pack(fill="x", pady=(0, 4))
        row = ttk.Frame(data)
        row.pack(fill="x", padx=4)
        self._add_button(row, "Open recording...", self.on_open_recording)
        self._add_button(row, "Open bundle...", self.on_open_bundle)
        self._add_button(row, "Save bundle...", self.on_save_bundle, needs_data=True)
        ttk.Separator(row, orient="vertical").pack(side="left", fill="y", padx=8, pady=3)
        self._add_button(row, "Synchronise", self.on_sync, needs_data=True)
        self.manual_button = self._add_button(row, "Manual sync", self.on_manual_sync, needs_data=True)
        ttk.Separator(row, orient="vertical").pack(side="left", fill="y", padx=8, pady=3)
        self.fill_button = ttk.Button(row, text="Normal size", command=self.fill_screen)
        self.fill_button.pack(side="left", padx=3, pady=2)
        self.open_var = tk.StringVar(value="")
        ttk.Label(data, textvariable=self.open_var, anchor="w").pack(fill="x", padx=8, pady=(0, 4))

        # Group 2: rarely needed settings, folded away so the default view shows only what the requirements ask for.
        self.advanced_toggle_var = tk.BooleanVar(value=False)
        self.advanced_toggle = ttk.Checkbutton(tab, text="Advanced  \u25be", style="Toolbutton",
                                               variable=self.advanced_toggle_var, command=self._toggle_advanced)
        self.advanced_toggle.pack(anchor="w", pady=(0, 4))
        self.advanced_panel = ttk.LabelFrame(tab, text="Advanced")
        row = ttk.Frame(self.advanced_panel)
        row.pack(fill="x", padx=4, pady=(2, 0))
        self._add_button(row, "Load IMU file...", self.on_load_imu)
        self._add_button(row, "Load video...", self.on_load_video)
        self.show_raw_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="show raw IMU axes (x, y, z)", variable=self.show_raw_var,
                        command=self._on_show_raw).pack(side="left", padx=(16, 4))
        row = ttk.Frame(self.advanced_panel)
        row.pack(fill="x", padx=4, pady=(0, 4))
        ttk.Label(row, text="Sync: IMU axis").pack(side="left", padx=(4, 2))
        self.axis_var = tk.StringVar(value="auto")
        ttk.Combobox(row, textvariable=self.axis_var, values=["auto", "x", "y", "z"],
                     width=3, state="readonly").pack(side="left")
        self.mirror_imu_var = tk.BooleanVar(value=False)
        self.mirror_video_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="flip IMU sign", variable=self.mirror_imu_var).pack(side="left", padx=10)
        ttk.Checkbutton(row, text="flip video x", variable=self.mirror_video_var).pack(side="left")
        ttk.Label(row, text="(auto: x and y, both signs, are tried; IMU sign applies to a fixed axis)").pack(side="left", padx=10)

        # Group 3: recording a new take. Folded away by default, it needs the camera and the sensor.
        self.record_toggle_var = tk.BooleanVar(value=False)
        self.record_toggle = ttk.Checkbutton(tab, text="Record a new take (camera + IMU)  \u25be", style="Toolbutton",
                                             variable=self.record_toggle_var, command=self._toggle_record_panel)
        self.record_toggle.pack(anchor="w", pady=(0, 4))
        self.record_panel = ttk.LabelFrame(tab, text="Record a new take")
        self._build_record_panel(self.record_panel)

        self.status_var = tk.StringVar(value="Open a recording or bundle, or record a new take.")
        self.status_label = ttk.Label(self.measurement_tab, textvariable=self.status_var, wraplength=1000)
        self.status_label.pack(fill="x", pady=(0, 6))
        self.status_label.bind("<Configure>", self._wrap_status)

        self.badge = tk.Label(self.measurement_tab, text="Sync: not done", anchor="w",
                              padx=8, pady=2, bg="#e0e0e0", fg="black")
        self.badge.pack(fill="x", pady=(0, 4))

        self.live_label = ttk.Label(self.measurement_tab, anchor="center")   # shown while recording
        # Plots on the right, the synchronised video (O1) on the left.
        self.body = ttk.Frame(self.measurement_tab)
        self.body.pack(fill="both", expand=True)
        self.video_panel = VideoPanel(self.body, self.window, lambda: self.track, self._on_video_cursor)
        self.video_panel.frame.pack(side="left", fill="y", padx=(0, 6))
        self._cursor_lines: list = []
        self.figure = Figure(figsize=(10, 7.5))
        self._build_axes()
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.body)
        # Tiny requested size: the plots take whatever space is left and never push past the window edge.
        self.canvas.get_tk_widget().configure(width=200, height=200)
        self.canvas.get_tk_widget().pack(side="left", fill="both", expand=True)
        self.canvas.mpl_connect("button_press_event", self._on_plot_click)

    def _build_record_panel(self, panel: ttk.LabelFrame) -> None:
        row = ttk.Frame(panel)
        row.pack(fill="x", padx=4, pady=(2, 0))
        self._add_button(row, "Check camera + marker", self.on_preview)
        self._add_button(row, "Record IMU + webcam", self.on_record)
        self.duration_var = tk.StringVar(value="15")
        self.camera_var = tk.StringVar(value="0")
        for label, var, width in (("seconds", self.duration_var, 4), ("camera index", self.camera_var, 3)):
            ttk.Label(row, text=label).pack(side="left", padx=(12, 2))
            ttk.Entry(row, textvariable=var, width=width).pack(side="left")
        self.fast_shutter_var = tk.BooleanVar(value=False)   # off: auto exposure is brighter
        ttk.Checkbutton(row, text="short exposure (less blur)", variable=self.fast_shutter_var).pack(side="left", padx=(14, 4))
        ttk.Label(row, text="exposure").pack(side="left", padx=(4, 2))
        self.exposure_var = tk.StringVar(value="-5")
        ttk.Entry(row, textvariable=self.exposure_var, width=4).pack(side="left")

        row = ttk.Frame(panel)
        row.pack(fill="x", padx=4, pady=(2, 4))
        ttk.Label(row, text="Name of the new take").pack(side="left", padx=(4, 2))
        self.name_var = tk.StringVar(value="")
        ttk.Entry(row, textvariable=self.name_var, width=22).pack(side="left")
        ttk.Label(row, text="(empty = luge_<date>_<time>; saved in data/<name>/)").pack(side="left", padx=(4, 14))
        self.imus = load_imus()
        self.addresses = [a for a, _ in self.imus]
        self.address_var = tk.StringVar(value=self.imus[0][0])
        self.imu_name_var = tk.StringVar(value=self.imus[0][1])
        ttk.Label(row, text="IMU").pack(side="left", padx=(0, 2))
        # Editable dropdown: pick an earlier sensor or type a new address.
        self.address_box = ttk.Combobox(row, textvariable=self.address_var, values=self._imu_labels(), width=30)
        self.address_box.pack(side="left")
        self.address_box.bind("<<ComboboxSelected>>", self._on_imu_picked)
        self.address_var.trace_add("write", lambda *_: self._fill_imu_name())
        ttk.Label(row, text="name").pack(side="left", padx=(8, 2))
        ttk.Entry(row, textvariable=self.imu_name_var, width=10).pack(side="left")

    def _build_axes(self) -> None:
        """Phase strip on top, then M2 (marker position, what the video next to it shows) and M1
        (acceleration, pitch change, pitch rate), all on one time axis. With "show raw IMU axes"
        two plots with all sensor axes come first (for checking a sensor)."""
        self.figure.clear()
        raw = self.show_raw_var.get()
        ratios = [0.2] + [1.0] * (6 if raw else 4)
        grid = self.figure.add_gridspec(len(ratios), 1, height_ratios=ratios, hspace=0.5,
                                        left=0.08, right=0.98, top=0.95, bottom=0.08)
        self.ax_strip = self.figure.add_subplot(grid[0])
        k = 1
        self.ax_acc = self.ax_gyr = None
        if raw:
            self.ax_acc = self.figure.add_subplot(grid[1], sharex=self.ax_strip)
            self.ax_gyr = self.figure.add_subplot(grid[2], sharex=self.ax_strip)
            k = 3
        self.ax_marker = self.figure.add_subplot(grid[k], sharex=self.ax_strip)
        self.ax_lin = self.figure.add_subplot(grid[k + 1], sharex=self.ax_strip)
        self.ax_alpha = self.figure.add_subplot(grid[k + 2], sharex=self.ax_strip)
        self.ax_omega = self.figure.add_subplot(grid[k + 3], sharex=self.ax_strip)

    def _imu_axes(self) -> list:
        """The IMU plots currently shown, top to bottom."""
        raw = [self.ax_acc, self.ax_gyr] if self.ax_acc is not None else []
        return raw + [self.ax_lin, self.ax_alpha, self.ax_omega]

    def _plot_axes(self) -> list:
        """All signal plots, top to bottom (the phase strip is not one)."""
        raw = [self.ax_acc, self.ax_gyr] if self.ax_acc is not None else []
        return raw + [self.ax_marker, self.ax_lin, self.ax_alpha, self.ax_omega]

    def _on_show_raw(self) -> None:
        self._build_axes()
        self.redraw()

    def _toggle_advanced(self) -> None:
        if self.advanced_toggle_var.get():
            self.advanced_panel.pack(fill="x", pady=(0, 4), after=self.advanced_toggle)
            self.advanced_toggle.configure(text="Advanced  \u25b4")
        else:
            self.advanced_panel.pack_forget()
            self.advanced_toggle.configure(text="Advanced  \u25be")

    def _toggle_record_panel(self) -> None:
        if self.record_toggle_var.get():
            self.record_panel.pack(fill="x", pady=(0, 4), after=self.record_toggle)
            self.record_toggle.configure(text="Record a new take (camera + IMU)  \u25b4")
        else:
            self.record_panel.pack_forget()
            self.record_toggle.configure(text="Record a new take (camera + IMU)  \u25be")

    def _wrap_status(self, event) -> None:
        if abs(int(self.status_label.cget("wraplength")) - (event.width - 10)) > 4:
            self.status_label.configure(wraplength=max(200, event.width - 10))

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
        self._busy = busy
        self._update_buttons()

    def _run_in_thread(self, work: Callable[[], None]) -> None:
        self._set_busy(True)

        def runner() -> None:
            try:
                work()
            except Exception as err:       # last safety net: show it, keep the app usable (rule 9)
                self._post(lambda: self._show_live(False))
                self._post_status(f"Unexpected error ({type(err).__name__}): {err}", error=True)
            finally:
                self._post(lambda: self._set_busy(False))

        threading.Thread(target=runner, daemon=True).start()

    # ---- loading --------------------------------------------------------

    def _ask_file(self, title: str, filetypes) -> str:
        return filedialog.askopenfilename(
            title=title, initialdir=DATA_DIR if os.path.isdir(DATA_DIR) else ".", filetypes=filetypes)

    def on_open_recording(self) -> None:
        """Pick an earlier take from data/: a plain recording (video + IMU csv) or a saved bundle."""
        entries = []   # (mtime, text shown, folder or (video, imu), is_bundle)
        for name, video, imu in list_recordings():
            entries.append((os.path.getmtime(imu), f"{name}      recording, tracked when opened", (video, imu), False))
        for name, folder in list_bundles():
            entries.append((os.path.getmtime(os.path.join(folder, "meta.json")),
                            f"{name}      bundle, opens at once", folder, True))
        entries.sort(key=lambda e: e[0], reverse=True)

        dialog = tk.Toplevel(self.window)
        dialog.title("Open recording")
        dialog.transient(self.window)
        dialog.geometry("460x380")
        ttk.Label(dialog, text=f"Takes found in {DATA_DIR}/ (newest first):").pack(anchor="w", padx=8, pady=(8, 0))
        listbox = tk.Listbox(dialog, exportselection=False)
        listbox.pack(fill="both", expand=True, padx=8, pady=6)
        for _, text, _, _ in entries:
            listbox.insert("end", text)
        if entries:
            listbox.selection_set(0)
        else:
            listbox.insert("end", f"(nothing in {DATA_DIR}/ yet, use Browse...)")

        def choose(_event=None) -> None:
            selection = listbox.curselection()
            if not entries or not selection:
                return
            _, _, target, is_bundle_entry = entries[selection[0]]
            dialog.destroy()
            if is_bundle_entry:
                self.open_bundle_path(target)
            else:
                self._open_recording(*target)

        def browse() -> None:
            folder = filedialog.askdirectory(parent=dialog, title="Pick a bundle folder or a recording folder",
                                             initialdir=DATA_DIR if os.path.isdir(DATA_DIR) else ".")
            if folder:
                dialog.destroy()
                self._open_folder(folder)

        listbox.bind("<Double-Button-1>", choose)
        row = ttk.Frame(dialog)
        row.pack(pady=(0, 8))
        ttk.Button(row, text="Open", command=choose).pack(side="left", padx=4)
        ttk.Button(row, text="Browse for another folder...", command=browse).pack(side="left", padx=4)
        dialog.grab_set()

    def _open_folder(self, folder: str) -> None:
        """A bundle folder, or a plain recording folder (one video + one IMU csv)."""
        if is_bundle(folder):
            self.open_bundle_path(folder)
            return
        files = find_recording_files(folder)
        if files is None:
            self.set_status(f"{folder} is neither a bundle (no meta.json) nor a recording folder "
                            "(one video and one IMU .csv).", error=True)
            return
        self._open_recording(*files)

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
        """Save everything of the open recording into one folder in data/ (a "bundle")."""
        if self.imu is None or self.track is None:
            self.set_status("Nothing to save: open a recording, or load an IMU file and a video, first.", error=True)
            return
        base = self.recording_name or os.path.splitext(os.path.basename(self.track.source))[0]
        default = base if base.endswith("_bundle") else base + "_bundle"
        raw = simpledialog.askstring(
            "Save bundle",
            "A bundle is one folder with the video, the IMU file, the tracking, the sync result\n"
            f"and your marks. It is saved in {DATA_DIR}/ and can be opened again with 'Open bundle'.\n\n"
            "Folder name:", initialvalue=default, parent=self.window)
        name = safe_name(raw or "")
        if not name:
            return
        folder = os.path.join(DATA_DIR, name)
        if os.path.exists(folder):
            if not is_bundle(folder):
                self.set_status(f"Not saved: {folder} exists and is not a bundle. Choose another name.", error=True)
                return
            if not messagebox.askyesno("Save bundle", f"{folder} already exists. Replace it?", parent=self.window):
                return
        meta = dict(self.meta)
        size_mm = self.analysis.marker_size_mm
        if size_mm:
            meta["marker_size_mm"] = size_mm
        else:
            meta.pop("marker_size_mm", None)
        rec = Recording(name=name, video_path=self.track.source, imu_path=self.imu_path,
                        imu=self.imu, track=self.track, annotations=self.annotations, meta=meta,
                        sync=dataclasses.replace(self.sync, imu_to_sled=self.imu_to_sled.tolist()) if self.sync else None)
        try:
            save_bundle(rec, folder)
        except (ValueError, OSError) as err:
            self.set_status(f"Not saved: {err}", error=True)
            return
        self.set_status(f"Saved bundle {folder}: video, IMU, tracking, "
                        f"{'sync result, ' if self.sync else ''}{len(self.annotations)} marks.")

    def on_open_bundle(self) -> None:
        folder = filedialog.askdirectory(title="Open a bundle folder (or a recording folder)",
                                         initialdir=DATA_DIR if os.path.isdir(DATA_DIR) else ".")
        if folder:
            self._open_folder(folder)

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
        self.imu_to_sled = np.array(rec.sync.imu_to_sled) if rec.sync and rec.sync.imu_to_sled else np.eye(3)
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

    def _confirm_single_file(self, what: str) -> bool:
        """Loading one file into an open recording makes a new pairing (the other half stays).
        Say so, because the old name, sync and marks no longer describe it."""
        manual = [a for a in self.annotations if a.source != AUTO]
        loses_marks = what == "video" and manual     # marks sit on the video clock
        if not self.recording_name and not loses_marks:
            return True
        lines = []
        if self.recording_name:
            lines.append(f"'{self.recording_name}' is open. Its {what} is replaced and the other file is kept, "
                         "so this becomes a new pairing (not that recording any more).")
        if loses_marks:
            lines.append(f"Your {len(manual)} marks belong to the old video and are removed.")
        lines.append("The sync is reset. Continue?")
        if not messagebox.askyesno(f"Load {what}", "\n\n".join(lines), parent=self.window):
            return False
        self.recording_name, self.meta = "", {}
        if what == "video":
            self.annotations = []
        return True

    def on_load_imu(self) -> None:
        path = self._ask_file("Open IMU CSV", [("CSV files", "*.csv"), ("All files", "*.*")])
        if path and self._confirm_single_file("IMU file"):
            self.load_imu_path(path)

    def load_imu_path(self, path: str) -> bool:
        """Load an IMU file and redraw. Returns False and shows a message on failure."""
        try:
            imu = load_imu(path)
        except (ValueError, OSError) as err:
            self.set_status(f"IMU file not loaded: {err}", error=True)
            return False
        self.imu = imu
        self.imu_to_sled = np.eye(3)
        self.imu_path = path
        self._reset_sync()
        self.set_status(f"IMU: {os.path.basename(path)}, {len(imu.t_s)} samples, {imu.t_s[-1]:.1f} s")
        self.redraw()
        return True

    def on_load_video(self) -> None:
        path = self._ask_file("Open video", [("Video", "*.mp4 *.avi *.mov"), ("All files", "*.*")])
        if path and self._confirm_single_file("video"):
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
        seen = ~np.isnan(track.x_px)
        found = int(seen.sum())
        message = (f"Video: {os.path.basename(track.source)}, {len(track.t_s)} frames, "
                   f"{track.t_s[-1]:.1f} s at {track.fps:.1f} fps, "
                   f"marker found in {found} frames ({100 * found / len(seen):.0f} %)")
        if 0 < found < len(seen):
            message += f", longest gap {_longest_gap_s(seen, track.fps):.2f} s"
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
            self.live_label.pack(before=self.body, pady=(0, 4))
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
                fps = record_webcam(video_path, duration_s, camera_index,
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
        self._post(lambda: self._after_record(imu_path, track, folder, fps))

    def _after_record(self, imu_path: str, track: MarkerTrack, folder: str, fps: float) -> None:
        if self.load_imu_path(imu_path):
            self._set_track(track)
            self.on_sync()
            note = f"  Camera delivered {fps:.1f} fps."
            if fps < 25:
                note += " LOW: more light, untick short exposure, other USB port; the sync gets coarser."
            self.status_var.set(f"{self.status_var.get()}{note}  Saved in {folder}")

    # ---- synchronisation ------------------------------------------------

    def _reset_sync(self) -> None:
        if self._manual_on:
            self._set_manual(False)
        self.sync = None
        self.imu_shifted = None
        self.annotations = [a for a in self.annotations if a.source != AUTO]

    def _apply_auto_marks(self) -> None:
        """Replace the automatic landmarks (movement start, max extension, peak speed) by fresh ones.
        Marks set by hand are kept."""
        self.annotations = [a for a in self.annotations if a.source != AUTO]
        if self.track is not None:
            self.annotations += auto_marks(self.track, self.sync)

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

    def _event_axis(self) -> str:
        """Axis for the event method. In the sled frame x is forward, so "auto" means x."""
        axis = self.axis_var.get()
        return "x" if axis == "auto" else axis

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
        # 1st choice: correlate sled acceleration in video and IMU (sync/xcorr.py). It needs no
        # final push in view (the marker leaves the frame there), which the event methods below do.
        try:
            xsync = xcorr_sync(self.track, self.imu, axis=self.axis_var.get(),
                               sign=-1 if self.mirror_imu_var.get() else 1)
        except ValueError as err:
            xsync, xcorr_note = None, f"acceleration correlation failed: {err}"
        else:
            xcorr_note = f"acceleration correlation {xsync.quality}: {xsync.note}"
        if xsync is not None and xsync.quality == "good":
            forward = forward_axis(xsync)        # IMU axis pointing in the direction of travel
            if forward[-1] in "xy" and forward != "+x":
                # Turn the IMU into the sled frame (x = direction of travel), so M1 shows the right plane.
                rotation = sled_rotation(forward)
                self.imu = to_sled_frame(self.imu, rotation)
                self.imu_to_sled = rotation @ self.imu_to_sled
            self.sync = dataclasses.replace(xsync, imu_to_sled=self.imu_to_sled.tolist())
            self.imu_shifted = shift_imu(self.imu, self.sync)
            self._apply_auto_marks()
            self.set_status(f"Synchronised by matching the sled acceleration in video and IMU. "
                            f"IMU sensor axis {forward} points in the direction of travel, so all IMU plots "
                            f"are rotated into the sled frame (x = travel, z = up).")
            self.redraw()
            return
        # 2nd choice: the lecturers' event method (max extension), then still phases.
        notes = [xcorr_note]
        try:
            video_event, flipped_video = self._try_both(
                lambda m: find_event_video(self.track, mirror_x=m), self.mirror_video_var.get())
            imu_event, flipped_imu = self._try_both(
                lambda m: find_event_imu(self.imu, axis=self._event_axis(), mirror=m),
                self.mirror_imu_var.get())
        except ValueError as err:
            still = self._still_events()      # fallback: movement start / stop
            if still is not None:
                video_event, imu_event = still
                self.sync = check_sync(estimate_offset(video_event, imu_event), self.track, self.imu)
                self.imu_shifted = shift_imu(self.imu, self.sync)
                self._apply_auto_marks()
                self.set_status(
                    f"Fallback sync on '{video_event.label}' (no max-extension event: {err}). "
                    f"IMU shifted by {self.sync.offset_s:+.2f} s.")
                self.redraw()
                return
            self._reset_sync()
            self._apply_auto_marks()                 # landmarks need no sync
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
        self._apply_auto_marks()
        self.set_status(
            f"Synchronised: event at {video_event.t_s:.2f} s in the video, "
            f"{imu_event.t_s:.2f} s in the IMU, IMU shifted by {self.sync.offset_s:+.2f} s."
            + (f" ({'; '.join(notes)})" if notes else ""))
        self.redraw()

    # ---- manual sync ----------------------------------------------------

    def _set_manual(self, on: bool) -> None:
        self._manual_on = on
        self._manual_video_t = None
        self.manual_button.configure(text="Cancel manual sync" if on else "Manual sync")

    def on_manual_sync(self) -> None:
        """Start (or cancel) picking the same landmark in the marker plot and an IMU plot."""
        if self.imu is None or self.track is None:
            self.set_status("Load an IMU file and a video first.", error=True)
            return
        self._set_manual(not self._manual_on)
        if self._manual_on:
            self.set_status("Manual sync, step 1: click the landmark (e.g. the turning point at "
                            "maximum extension) in the bottom marker plot. Click the button again to cancel.")
        else:
            self.set_status("Manual sync cancelled.")

    def _on_video_cursor(self, t_s: float) -> None:
        """The video panel moved: move the cursor line in every plot."""
        for line in self._cursor_lines:
            line.set_xdata([t_s, t_s])
        self.canvas.draw_idle()

    def _on_plot_click(self, event) -> None:
        if not self._manual_on and event.inaxes is not None and event.xdata is not None:
            self.video_panel.set_cursor(float(event.xdata))       # jump the video there (O1)
            return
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
        if event.inaxes is self.ax_marker:
            self.set_status("Step 2: click the same moment in an IMU plot (not the marker plot).", error=True)
            return
        # The IMU plots show the shifted clock once synchronised; the sync needs the raw IMU clock.
        shown_offset = self.sync.offset_s if self.imu_shifted is not None and self.sync is not None else 0.0
        imu_t = float(event.xdata) - shown_offset
        self.sync = manual_sync(self._manual_video_t, imu_t, self.track, self.imu)
        self.imu_shifted = shift_imu(self.imu, self.sync)
        self._set_manual(False)
        self._apply_auto_marks()
        self.set_status(f"Manual sync: IMU shifted by {self.sync.offset_s:+.2f} s.")
        self.redraw()

    # ---- plotting -------------------------------------------------------

    def _update_badge(self) -> None:
        text, bg, fg = sync_badge(self.sync, self.track)
        self.badge.configure(text=text, bg=bg, fg=fg)

    def _plot_alpha_omega(self, imu: ImuRecording) -> None:
        """M1: x-z acceleration (gravity removed), change of pitch from rest and pitch rate.

        Pitch is shown as the change from the still start (delta theta), not the absolute tilt:
        the sensor sits about 11 deg tilted on the seat, the movement only adds 1-2 deg."""
        pitch = pitch_deg(imu)
        lin = linear_acc_xz(imu, pitch)
        plot_signal(self.ax_lin, imu.t_s, lin[:, 0], COLOUR["x"], "a_x  (direction of travel)")
        plot_signal(self.ax_lin, imu.t_s, lin[:, 1], COLOUR["z"], "a_z  (up, gravity removed)")
        legend(self.ax_lin, ncol=2)
        rest = imu.t_s <= imu.t_s[0] + 1.0
        d_pitch = pitch - float(np.median(pitch[rest]))
        plot_signal(self.ax_alpha, imu.t_s, d_pitch, COLOUR["pitch"], None, show_raw=False, symmetric=False)
        omega = imu.gyr[:, 1] - gyro_bias(imu)               # the gyro reads ~0.9 deg/s at rest
        plot_signal(self.ax_omega, imu.t_s, omega, COLOUR["rate"], None)

    def _update_info(self) -> None:
        """What is open, and facts about the data that expose a wrong file or a bad take at a glance."""
        has_data = self.track is not None or self.imu is not None
        if not has_data:
            self.open_var.set("Nothing open yet.")
            return
        head = f"Open: {self.recording_name}" if self.recording_name else "Open: files loaded one by one"
        parts = []
        if self.track is not None:
            parts.append(f"video {self.track.t_s[-1]:.1f} s, {self.track.fps:.1f} fps, "
                         f"marker found in {100 * self.track.found.mean():.0f} % of the frames")
        else:
            parts.append("no video yet")
        if self.imu is not None and len(self.imu.t_s) > 1:
            rate = 1.0 / float(np.median(np.diff(self.imu.t_s)))
            parts.append(f"IMU {self.imu.t_s[-1]:.1f} s at {rate:.0f} Hz")
        else:
            parts.append("no IMU file yet")
        self.open_var.set(head + "   |   " + "   |   ".join(parts))

    def _m_per_px(self) -> float | None:
        """Scale from the printed marker size (Analysis tab, default 150 mm), None = pixels."""
        return metres_per_px(self.track, self.analysis.marker_size_mm) if self.track is not None else None

    def _time_range(self) -> tuple[float, float]:
        """The plots show the video span: the IMU records 2 s longer, but there is nothing to compare there."""
        if self.track is not None:
            return float(self.track.t_s[0]), float(self.track.t_s[-1])
        imu = self.imu_shifted or self.imu
        return (float(imu.t_s[0]), float(imu.t_s[-1])) if imu is not None else (0.0, 1.0)

    def phases(self) -> list[tuple[str, float, float]]:
        """Rest, rocking, push, glide on the video clock (push end from the IMU once synchronised)."""
        t_ext = next((a.t_s for a in self.annotations if a.label == "max extension"), None)
        push = push_phase(self.imu_shifted, t_ext) if (self.imu_shifted is not None and t_ext is not None) else None
        return start_phases(self.annotations, self._time_range()[1] + 5.0, push.end_s if push else None)

    def landmark_s(self) -> float | None:
        return self.sync.video_event.t_s if self.sync is not None else None

    def user_marks(self) -> list[Annotation]:
        return [a for a in self.annotations if a.source != AUTO]

    def _plot_marker(self) -> None:
        """M2: marker position in the sled frame (x travel, z up) from its start, in metres if the
        marker size is known. z stays flat on level ground: that is the measurement, not a fault."""
        ax = self.ax_marker
        if self.track is None:
            ax.text(0.5, 0.5, "no video loaded", ha="center", va="center", transform=ax.transAxes, color="#666")
            return
        scale = self._m_per_px()
        unit = "m" if scale else "px"
        x_fwd, z_up = sled_frame_xy(self.track, travel_sign(self.track, self.sync))
        k = scale or 1.0
        ax.plot(self.track.t_s, x_fwd * k, color=COLOUR["x"], linewidth=1.7, label="x  (direction of travel)")
        ax.plot(self.track.t_s, z_up * k, color=COLOUR["z"], linewidth=1.7, label="z  (up)")
        shade_lost(ax, self.track)
        fit_limits(ax, x_fwd * k, z_up * k, symmetric=False)
        legend(ax)
        ax.set_ylabel(f"x, z  [{unit}]", fontsize=9)
        if scale:
            ax.set_title(f"M2  Camera: marker position from its start  ({scale * 1000:.2f} mm/px, "
                         f"{self.analysis.marker_size_mm:g} mm marker)", loc="left", fontsize=9,
                         color=COLOUR["caption"], pad=3)

    def redraw(self) -> None:
        self._update_badge()
        imu = self.imu_shifted or self.imu          # shifted copy once synchronised
        titles = {
            self.ax_marker: ("M2  Camera: marker position from its start  (pixels: marker size unknown)", "x, z  [px]"),
            self.ax_lin: ("M1  IMU: acceleration in x-z, gravity removed", "a  [m/s\u00b2]"),
            self.ax_alpha: ("M1  IMU: seat pitch, change from the still start (+ nose up)", "\u0394\u03b8  [deg]"),
            self.ax_omega: ("M1  IMU: pitch rate about the lateral axis y", "\u03c9_y  [deg/s]"),
        }
        if self.ax_acc is not None:
            titles[self.ax_acc] = ("Raw IMU acceleration, sensor axes (sled frame after sync)", "raw a  [m/s\u00b2]")
            titles[self.ax_gyr] = ("Raw IMU angular rate, sensor axes (sled frame after sync)", "raw \u03c9  [deg/s]")
        for ax in self._plot_axes():
            ax.clear()
            style_axis(ax, *titles[ax])

        if imu is not None:
            if self.ax_acc is not None:
                for k, (axis, colour) in enumerate(zip("xyz", (COLOUR["x"], "#999999", COLOUR["z"]))):
                    self.ax_acc.plot(imu.t_s, imu.acc[:, k], label=axis, linewidth=0.7, color=colour)
                    self.ax_gyr.plot(imu.t_s, imu.gyr[:, k], label=axis, linewidth=0.7, color=colour)
                legend(self.ax_acc)
            self._plot_alpha_omega(imu)
        else:
            for ax in self._imu_axes():
                ax.text(0.5, 0.5, "no IMU file loaded", ha="center", va="center", transform=ax.transAxes, color="#666")
        self._plot_marker()

        t0, t1 = self._time_range()
        phases = self.phases() if self.sync is not None else []
        for ax in self._plot_axes():
            shade_phases(ax, phases)
            ax.tick_params(labelbottom=False)         # one time axis at the bottom is enough
        draw_lines(self._plot_axes(), self.landmark_s(), self.user_marks())
        draw_phase_strip(self.ax_strip, phases, (t0, t1), self.landmark_s(), self.user_marks())
        self.ax_omega.tick_params(labelbottom=True)
        self.ax_omega.set_xlabel("time on the video clock  t [s]    (bold: 3 Hz low-pass, faint: raw)" if self.sync else
                                 "time [s]  (IMU on its own clock until synchronised)", fontsize=9)
        self.ax_strip.set_xlim(t0, t1)
        self.figure.align_ylabels(self._plot_axes())
        self._update_info()
        self._update_buttons()
        self.video_panel.refresh()
        t = self.video_panel.cursor_s
        self._cursor_lines = ([ax.axvline(t, color=COLOUR["cursor"], linewidth=1.2, zorder=5)
                               for ax in self._plot_axes()] if self.track is not None else [])
        self.canvas.draw_idle()
        self.analysis.refresh()


def run_app(bundle_folder: str | None = None) -> None:
    """Open the window; if `bundle_folder` is given, open that bundle first (used by run.bat)."""
    window = tk.Tk()
    app = App(window)
    if bundle_folder:
        app.open_bundle_path(bundle_folder)
    window.mainloop()
