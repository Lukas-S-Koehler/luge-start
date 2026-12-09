"""Analysis tab (requirements O1, O3, O4, O5): video player, plots and markers on one clock.

Left: the video with the marker trail, a slider, play / step buttons and the list of
user markers. Right: stacked plots on the *video clock* (the IMU is already shifted by
the sync). One time cursor ties everything together: dragging the slider, playing,
clicking in a plot or picking a marker moves the video frame and the vertical line in
every plot (O5). Markers such as "1st push" are drawn in all plots and saved with the
bundle (O3). The bottom plot checks the sync: marker acceleration and IMU acceleration
along one axis should look alike (plan 5.3, "independent validation").

The tab owns no data. It reads what `App` holds (track, imu, sync, annotations) each
time `refresh()` is called, so the Measurement and Analysis tabs always agree.
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk
from tkinter import simpledialog

import cv2
import numpy as np
from PIL import Image, ImageTk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from ..analysis.compare import make_take
from ..analysis.kinematics import Kinematics, agreement, kinematics, sled_frame_xy
from ..sync.xcorr import MAX_GAP_FRAMES, travel_sign
from ..analysis.summary import start_summary
from .plotting import (COLOUR, draw_lines, draw_phase_strip, fit_limits, legend, plot_signal, shade_lost,
                       shade_phases, style_axis, sync_badge)
from ..analysis.summary import push_phase
from ..imu.processing import gyro_bias, linear_acc_xz, lowpass, pitch_deg
from ..models import Annotation
from .compare import CompareWindow
from ..vision.video import VideoReader, frame_index_at

VIDEO_WIDTH_PX = 520
TRAIL_FRAMES = 30
TICK_MS = 33
SPEEDS = ("0.25x", "0.5x", "1x")
IMU_LOWPASS_HZ = 8.0
CURSOR_COLOUR = "black"
DEFAULT_MARKER_SIZE_MM = 150.0   # the team's printed ArUco marker (side length, Lukas 2026-12-09)


class AnalysisTab:
    def __init__(self, parent: ttk.Frame, app) -> None:
        self.app = app
        self.window = app.window
        self.reader: VideoReader | None = None
        self.kin: Kinematics | None = None
        self._kin_key: tuple | None = None        # (track id, marker size) the kinematics were built for
        self._kin_error = ""
        self._pitch_cache: tuple[int, np.ndarray] | None = None
        self.cursor_s = 0.0
        self.playing = False
        self._play_t0 = 0.0                        # wall clock and cursor at the start of playback
        self._play_cursor0 = 0.0
        self._shown_index = -1
        self._photo = None                         # keeps the Tk image alive
        self._cursor_lines: list = []

        self._build(parent)

    # ---- layout ---------------------------------------------------------

    def _build(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent)
        top.pack(fill="x", pady=(0, 4))
        ttk.Button(top, text="Open bundle", command=self.app.on_open_bundle).pack(side="left", padx=4)
        ttk.Button(top, text="Save bundle", command=self.app.on_save_bundle).pack(side="left", padx=4)
        ttk.Button(top, text="Compare...", command=self.open_compare).pack(side="left", padx=(14, 4))
        self.advanced_var = tk.BooleanVar(value=False)
        self.advanced_toggle = ttk.Checkbutton(top, text="Advanced  ▾", style="Toolbutton",
                                               variable=self.advanced_var, command=self._toggle_advanced)
        self.advanced_toggle.pack(side="left", padx=(14, 4))

        # Rarely needed settings, folded away (same idea as the Measurement tab).
        self.advanced_panel = ttk.Frame(parent)
        ttk.Label(self.advanced_panel, text="marker size [mm]").pack(side="left", padx=(4, 2))
        self.size_var = tk.StringVar(value=f"{DEFAULT_MARKER_SIZE_MM:g}")
        size_entry = ttk.Entry(self.advanced_panel, textvariable=self.size_var, width=6)
        size_entry.pack(side="left")
        size_entry.bind("<Return>", lambda _e: self.refresh())
        # Update while typing too: on macOS a click into the plots does not take the focus
        # from the entry, so <FocusOut> never fired and the plots stayed in pixels.
        self._size_job = None
        self.size_var.trace_add("write", lambda *_a: self._refresh_soon())
        ttk.Label(self.advanced_panel, text="(gives m instead of px)").pack(side="left", padx=4)
        self.more_plots_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.advanced_panel, text="more plots (IMU pitch and pitch rate)",
                        variable=self.more_plots_var, command=self._on_more_plots).pack(side="left", padx=(14, 4))

        self.badge = tk.Label(parent, text="Sync: not done", anchor="w", padx=8, pady=2, bg="#e0e0e0", fg="black")
        self.badge.pack(fill="x", pady=(0, 4))

        body = ttk.Frame(parent)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="y", padx=(0, 8))
        self.video_label = tk.Label(left, text="no video", bg="black", fg="white",
                                    width=VIDEO_WIDTH_PX // 8, height=18)
        self.video_label.pack()

        controls = ttk.Frame(left)
        controls.pack(fill="x", pady=4)
        ttk.Button(controls, text="<", width=3, command=lambda: self.step(-1)).pack(side="left")
        self.play_button = ttk.Button(controls, text="Play", width=7, command=self.toggle_play)
        self.play_button.pack(side="left", padx=2)
        ttk.Button(controls, text=">", width=3, command=lambda: self.step(1)).pack(side="left")
        self.speed_var = tk.StringVar(value="1x")
        ttk.Combobox(controls, textvariable=self.speed_var, values=SPEEDS, width=5,
                     state="readonly").pack(side="left", padx=6)
        self.time_var = tk.StringVar(value="t = 0.000 s   frame 0")
        # Fixed width: a label that grows would resize the plots next to it (shaking).
        ttk.Label(controls, textvariable=self.time_var, width=26, font="TkFixedFont",
                  anchor="w").pack(side="left", padx=6)

        self.slider_var = tk.DoubleVar(value=0.0)
        self.slider = ttk.Scale(left, from_=0.0, to=1.0, variable=self.slider_var, command=self._on_slider)
        self.slider.pack(fill="x")

        ttk.Label(left, text="Markers (click to jump)").pack(anchor="w", pady=(10, 2))
        self.marker_list = tk.Listbox(left, height=7, exportselection=False)
        self.marker_list.pack(fill="x")
        self.marker_list.bind("<<ListboxSelect>>", self._on_marker_picked)
        row = ttk.Frame(left)
        row.pack(fill="x", pady=4)
        ttk.Button(row, text="Add at cursor", command=self.add_marker).pack(side="left", padx=(0, 4))
        ttk.Button(row, text="Rename", command=self.rename_marker).pack(side="left", padx=4)
        ttk.Button(row, text="Delete", command=self.delete_marker).pack(side="left", padx=4)

        self.info_var = tk.StringVar(value="")
        ttk.Label(left, textvariable=self.info_var, wraplength=VIDEO_WIDTH_PX, justify="left").pack(anchor="w", pady=6)
        summary = ttk.LabelFrame(left, text="Start summary (video + IMU)")
        summary.pack(fill="x", pady=(0, 4))
        self.summary_var = tk.StringVar(value="Synchronise a recording to see the key numbers of the start.")
        ttk.Label(summary, textvariable=self.summary_var, font=("Courier", 11), justify="left").pack(anchor="w", padx=4, pady=4)

        self.figure = Figure(figsize=(5.5, 7))
        self._build_axes()
        self.canvas = FigureCanvasTkAgg(self.figure, master=body)
        # Tiny requested size: the plots take whatever space is left and never push past the window edge.
        self.canvas.get_tk_widget().configure(width=200, height=200)
        self.canvas.get_tk_widget().pack(side="left", fill="both", expand=True)
        self.canvas.mpl_connect("button_press_event", self._on_plot_mouse)
        self.canvas.mpl_connect("motion_notify_event", self._on_plot_mouse)

    def _build_axes(self) -> None:
        """The start along the direction of travel, in SI units: position, velocity and
        acceleration (video and IMU on top of each other), under the same phase strip as the
        Measurement tab. "More plots" adds the IMU pitch change and pitch rate."""
        self.figure.clear()
        more = self.more_plots_var.get()
        ratios = [0.2] + [1.0] * (5 if more else 3)
        grid = self.figure.add_gridspec(len(ratios), 1, height_ratios=ratios, hspace=0.5,
                                        left=0.11, right=0.98, top=0.95, bottom=0.07)
        self.ax_strip = self.figure.add_subplot(grid[0])
        self.ax_pos = self.figure.add_subplot(grid[1], sharex=self.ax_strip)
        self.ax_speed = self.figure.add_subplot(grid[2], sharex=self.ax_strip)
        self.ax_acc = self.figure.add_subplot(grid[3], sharex=self.ax_strip)
        self.ax_alpha = self.figure.add_subplot(grid[4], sharex=self.ax_strip) if more else None
        self.ax_omega = self.figure.add_subplot(grid[5], sharex=self.ax_strip) if more else None

    def _shown_axes(self) -> list:
        """The plots currently shown, top to bottom."""
        return [ax for ax in (self.ax_pos, self.ax_speed, self.ax_acc, self.ax_alpha, self.ax_omega)
                if ax is not None]

    def _refresh_soon(self) -> None:
        """Refresh once typing pauses (0.4 s), not on every key."""
        if self._size_job is not None:
            self.window.after_cancel(self._size_job)
        self._size_job = self.window.after(400, self._size_typed)

    def _size_typed(self) -> None:
        self._size_job = None
        self.refresh()

    def _on_more_plots(self) -> None:
        self._build_axes()
        self.refresh()

    def _toggle_advanced(self) -> None:
        if self.advanced_var.get():
            self.advanced_panel.pack(fill="x", pady=(0, 4), before=self.badge)
            self.advanced_toggle.configure(text="Advanced  ▴")
        else:
            self.advanced_panel.pack_forget()
            self.advanced_toggle.configure(text="Advanced  ▾")

    # ---- data from the app ----------------------------------------------

    @property
    def marker_size_mm(self) -> float | None:
        try:
            value = float(self.size_var.get().replace(",", "."))
        except ValueError:
            return None
        return value if value > 0 else None

    def set_marker_size(self, size_mm: float | None) -> None:
        self.size_var.set(f"{size_mm or DEFAULT_MARKER_SIZE_MM:g}")

    def _time_range(self) -> tuple[float, float]:
        track = self.app.track
        if track is not None:
            return float(track.t_s[0]), float(track.t_s[-1])
        imu = self.app.imu_shifted or self.app.imu
        if imu is not None:
            return float(imu.t_s[0]), float(imu.t_s[-1])
        return 0.0, 1.0

    def _sync_video(self) -> None:
        """Open the reader for the current track's video (if it changed) and rebuild the kinematics."""
        track = self.app.track
        source = track.source if track is not None else None
        if self.reader is not None and (source is None or self.reader.path != source):
            self.reader.close()
            self.reader, self._shown_index = None, -1
        if self.reader is None and source:
            try:
                self.reader = VideoReader(source)
            except ValueError as err:
                self.info_var.set(str(err))

        sign = travel_sign(track, self.app.sync) if track is not None else 1
        key = (id(track), self.marker_size_mm, sign)
        if key != self._kin_key:
            self._kin_key, self.kin, self._kin_error = key, None, ""
            if track is not None:
                try:
                    self.kin = kinematics(track, self.marker_size_mm, forward_sign=sign)
                except ValueError as err:
                    self._kin_error = str(err)

    # ---- cursor and player ----------------------------------------------

    def _set_cursor(self, t_s: float, from_slider: bool = False) -> None:
        t0, t1 = self._time_range()
        self.cursor_s = min(max(t_s, t0), t1)
        if not from_slider:
            self.slider_var.set(self.cursor_s)
        for line in self._cursor_lines:
            line.set_xdata([self.cursor_s, self.cursor_s])
        track = self.app.track
        index = frame_index_at(track.t_s, self.cursor_s) if track is not None else 0
        self.time_var.set(f"t = {self.cursor_s:7.3f} s   frame {index:4d}")
        self._show_frame(index)
        self.canvas.draw_idle()

    def _on_slider(self, value: str) -> None:
        self.playing = False
        self.play_button.configure(text="Play")
        self._set_cursor(float(value), from_slider=True)

    def _on_plot_mouse(self, event) -> None:
        if event.inaxes is None or event.xdata is None:
            return
        if event.name == "motion_notify_event" and not event.button:
            return
        self._set_cursor(float(event.xdata))

    def step(self, frames: int) -> None:
        track = self.app.track
        if track is None:
            return
        index = frame_index_at(track.t_s, self.cursor_s) + frames
        index = min(max(index, 0), len(track.t_s) - 1)
        self._set_cursor(float(track.t_s[index]))

    def toggle_play(self) -> None:
        if self.playing:
            self.playing = False
            self.play_button.configure(text="Play")
            return
        if self.app.track is None:
            return
        t0, t1 = self._time_range()
        if self.cursor_s >= t1 - 1e-6:
            self._set_cursor(t0)
        self.playing = True
        self.play_button.configure(text="Pause")
        self._play_cursor0 = self.cursor_s
        self._play_t0 = time.monotonic()
        self._tick()

    def _tick(self) -> None:
        if not self.playing:
            return
        speed = float(self.speed_var.get().rstrip("x"))
        now = time.monotonic()
        target = self._play_cursor0 + (now - self._play_t0) * speed
        _, t1 = self._time_range()
        self._set_cursor(min(target, t1))
        if target >= t1:
            self.playing = False
            self.play_button.configure(text="Play")
            return
        self.window.after(TICK_MS, self._tick)

    def _show_frame(self, index: int) -> None:
        if self.reader is None or index == self._shown_index:
            return
        frame = self.reader.frame(index)
        if frame is None:
            return
        self._shown_index = index
        height, width = frame.shape[:2]
        scale = VIDEO_WIDTH_PX / width
        shown = cv2.resize(frame, (VIDEO_WIDTH_PX, int(height * scale)))
        self._draw_marker_overlay(shown, index, scale)
        self._photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(shown, cv2.COLOR_BGR2RGB)))
        self.video_label.configure(image=self._photo, text="", width=0, height=0)

    def _draw_marker_overlay(self, image: np.ndarray, index: int, scale: float) -> None:
        """Trail of the last frames, and a ring on the marker (red text if it was lost here)."""
        track = self.app.track
        if track is None or index >= len(track.x_px):
            return
        lo = max(0, index - TRAIL_FRAMES)
        points = [(int(track.x_px[i] * scale), int(track.y_px[i] * scale))
                  for i in range(lo, index + 1) if track.found[i]]
        for a, b in zip(points, points[1:]):
            cv2.line(image, a, b, (0, 215, 255), 2)
        if track.found[index]:
            cv2.circle(image, points[-1], 12, (0, 255, 0), 2)
        else:
            cv2.putText(image, "marker lost", (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

    # ---- compare (O4) -----------------------------------------------------

    def open_compare(self) -> None:
        app = self.app
        if app.track is None and app.imu is None:
            self.info_var.set("Load or open a recording first, then compare it with another bundle.")
            return
        take = make_take(app.recording_name or "current", app.track, app.imu, app.sync, self.marker_size_mm)
        CompareWindow(self.window, take, initial_dir="data")

    # ---- markers (O3) -----------------------------------------------------

    def _sorted_annotations(self) -> list[Annotation]:
        return sorted(self.app.annotations, key=lambda a: a.t_s)

    def _selected_marker(self) -> Annotation | None:
        selection = self.marker_list.curselection()
        items = self._sorted_annotations()
        return items[selection[0]] if selection and selection[0] < len(items) else None

    def _on_marker_picked(self, _event=None) -> None:
        marker = self._selected_marker()
        if marker is not None:
            self._set_cursor(marker.t_s)

    def add_marker(self) -> None:
        label = simpledialog.askstring("New marker", f"Label for t = {self.cursor_s:.2f} s:",
                                       initialvalue="1st push", parent=self.window)
        if label and label.strip():
            self.app.annotations.append(Annotation(t_s=self.cursor_s, label=label.strip()))
            self.refresh()

    def rename_marker(self) -> None:
        marker = self._selected_marker()
        if marker is None:
            self.info_var.set("Select a marker in the list first.")
            return
        label = simpledialog.askstring("Rename marker", "New label:", initialvalue=marker.label, parent=self.window)
        if label and label.strip():
            marker.label = label.strip()
            self.refresh()

    def delete_marker(self) -> None:
        marker = self._selected_marker()
        if marker is None:
            self.info_var.set("Select a marker in the list first.")
            return
        self.app.annotations.remove(marker)
        self.refresh()

    # ---- plotting ---------------------------------------------------------

    def _pitch(self, imu) -> np.ndarray:
        """Pitch angle, cached per IMU object (the complementary filter is a Python loop)."""
        # Keep the object itself, not id(imu): a freed object's id can be reused by the next one.
        if self._pitch_cache is None or self._pitch_cache[0] is not imu:
            self._pitch_cache = (imu, pitch_deg(imu))
        return self._pitch_cache[1]

    def _imu_forward_acc(self, imu) -> np.ndarray:
        """IMU acceleration along the direction of travel, gravity removed, low-passed (m/s^2).
        After Synchronise the IMU is in the sled frame, so this is sensor x."""
        return lowpass(linear_acc_xz(imu, self._pitch(imu))[:, 0], imu.t_s, IMU_LOWPASS_HZ)

    def _update_summary(self) -> None:
        """Key numbers of the start (analysis/summary.py); the IMU part needs a sync."""
        app = self.app
        if app.track is None:
            self.summary_var.set("Synchronise a recording to see the key numbers of the start.")
            return
        imu = app.imu_shifted if app.sync is not None else None
        result = start_summary(app.track, imu, app.annotations, self.kin.m_per_px if self.kin else None)
        text = result.text() or "No landmarks yet: press Synchronise in the Measurement tab."
        if app.sync is None:
            text += "\n(IMU numbers appear after Synchronise.)"
        self.summary_var.set(text)

    def _update_badge(self) -> None:
        text, bg, fg = sync_badge(self.app.sync, self.app.track)
        self.badge.configure(text=text, bg=bg, fg=fg)

    @staticmethod
    def _placeholder(ax, text: str) -> None:
        ax.text(0.5, 0.5, text, ha="center", va="center", transform=ax.transAxes, color="#666666")

    def _rocking_window(self) -> tuple[float, float] | None:
        """Movement start .. max extension: the stretch both sensors see cleanly."""
        marks = {a.label: a.t_s for a in self.app.annotations}
        if "max extension" not in marks:
            return None
        return marks.get("movement start", self._time_range()[0]), marks["max extension"]

    def _plot_position(self, track, kin) -> None:
        ax, u = self.ax_pos, kin.unit
        seen = _seen_on_grid(track, kin.t_s)
        x_raw, _ = sled_frame_xy(track, travel_sign(track, self.app.sync))
        ax.plot(track.t_s, x_raw * (kin.m_per_px or 1.0), ".", markersize=2, color="#9db4c0",
                label="x  per frame")
        x, z = np.where(seen, kin.x, np.nan), np.where(seen, kin.y, np.nan)
        ax.plot(kin.t_s, x, color=COLOUR["x"], linewidth=1.7, label="x  (direction of travel)")
        ax.plot(kin.t_s, z, color=COLOUR["z"], linewidth=1.7, label="z  (up)")
        shade_lost(ax, track)
        fit_limits(ax, x, z, symmetric=False)
        legend(ax, ncol=4)

    def _plot_velocity(self, track, kin, imu) -> None:
        """Video velocity where the marker is seen; through the push, where the camera loses the
        marker, the IMU acceleration integrated from max extension (short, so drift stays small)."""
        ax = self.ax_speed
        seen = _seen_on_grid(track, kin.t_s)
        v_video = np.where(seen, kin.vx, np.nan)
        ax.plot(kin.t_s, v_video, color=COLOUR["video"], linewidth=1.7, label="video (marker)")
        shade_lost(ax, track, label=False)
        signals = [v_video]
        window = self._rocking_window()
        if imu is not None and self.app.sync is not None and window is not None and kin.unit == "m":
            t_ext = window[1]
            push = push_phase(imu, t_ext)
            if push is not None:
                t, a = imu.t_s, self._imu_forward_acc(imu)       # same gravity-removed signal as the plot below
                span = (t >= t_ext) & (t <= push.end_s + 0.3)
                v0 = float(np.interp(t_ext, kin.t_s, kin.vx))
                v_imu = v0 + np.concatenate([[0.0], np.cumsum(0.5 * (a[span][1:] + a[span][:-1]) * np.diff(t[span]))])
                ax.plot(t[span], v_imu, color=COLOUR["imu"], linewidth=1.7, linestyle="--",
                        label="IMU, integrated through the push")
                signals.append(v_imu)
        fit_limits(ax, *signals)
        legend(ax, ncol=2)

    def _plot_acceleration(self, imu) -> None:
        """Acceleration along the direction of travel: IMU and video on top of each other.

        Two sensors, one quantity: if they agree, the sync and both measurements are right.
        In metres the amplitudes are comparable too, not only the shape. Agreement is computed
        over the rocking (movement start .. max extension), the stretch both sensors see."""
        ax, kin = self.ax_acc, self.kin
        if imu is None and kin is None:
            self._placeholder(ax, "no data")
            return
        imu_acc = self._imu_forward_acc(imu) if imu is not None else None
        video_acc = None
        if kin is not None:
            video_acc = np.where(_seen_on_grid(self.app.track, kin.t_s, edge_frames=4), kin.ax, np.nan)
        same_units = kin is not None and kin.unit == "m"
        signals = []
        if video_acc is not None and (same_units or imu_acc is None):
            ax.plot(kin.t_s, video_acc, color=COLOUR["video"], linewidth=1.5, label="video (marker)")
            signals.append(video_acc)
        if imu_acc is not None and (same_units or kin is None):
            ax.plot(imu.t_s, imu_acc, color=COLOUR["imu"], linewidth=1.3, label="IMU")
            signals.append(imu_acc)
        if signals:
            fit_limits(ax, *signals)
        if video_acc is not None and imu_acc is not None and not same_units:
            self._placeholder(ax, "Enter the marker size (Advanced) to compare video and IMU in m/s\u00b2")
        legend(ax, ncol=2)
        window = self._rocking_window()
        if same_units and imu_acc is not None and window is not None:
            inside = (kin.t_s >= window[0]) & (kin.t_s <= window[1]) & ~np.isnan(video_acc)
            r = agreement(kin.t_s[inside], video_acc[inside], imu.t_s, imu_acc)
            imu_on_grid = np.interp(kin.t_s[inside], imu.t_s, imu_acc)
            v = video_acc[inside]
            ratio = float(imu_on_grid @ v / (v @ v)) if inside.sum() > 10 else float("nan")
            if not np.isnan(r):
                ax.set_title(f"Acceleration along x: video vs IMU   (during rocking: r = {r:.2f}, "
                             f"IMU/video amplitude = {ratio:.2f})", loc="left", fontsize=9,
                             color=COLOUR["caption"], pad=3)

    def refresh(self) -> None:
        """Rebuild plots and player from the app's current data. Cheap enough to call on every change."""
        self._sync_video()
        self._update_badge()
        t0, t1 = self._time_range()
        self.slider.configure(from_=t0, to=max(t1, t0 + 1e-3))
        track, imu, kin = self.app.track, self.app.imu_shifted or self.app.imu, self.kin
        u = kin.unit if kin is not None else "px"
        titles = {
            self.ax_pos: ("Position from the start (video)", f"x, z  [{u}]"),
            self.ax_speed: ("Velocity along x", f"v_x  [{u}/s]"),
            self.ax_acc: ("Acceleration along x: video vs IMU", f"a_x  [{u}/s\u00b2]" if u == "px" else "a_x  [m/s\u00b2]"),
        }
        if self.ax_alpha is not None:
            titles[self.ax_alpha] = ("IMU: seat pitch, change from the still start (+ nose up)", "\u0394\u03b8  [deg]")
            titles[self.ax_omega] = ("IMU: pitch rate about the lateral axis y", "\u03c9_y  [deg/s]")
        for ax in self._shown_axes():
            ax.clear()
            style_axis(ax, *titles[ax])

        if kin is not None and track is not None:
            self._plot_position(track, kin)
            self._plot_velocity(track, kin, self.app.imu_shifted if self.app.sync is not None else None)
        else:
            self._placeholder(self.ax_pos, self._kin_error or "no video data")
        self._plot_acceleration(imu)
        if self.ax_alpha is not None:
            if imu is not None:
                pitch = self._pitch(imu)
                rest = imu.t_s <= imu.t_s[0] + 1.0
                plot_signal(self.ax_alpha, imu.t_s, pitch - float(np.median(pitch[rest])), COLOUR["pitch"], None,
                            show_raw=False, symmetric=False)
                plot_signal(self.ax_omega, imu.t_s, imu.gyr[:, 1] - gyro_bias(imu), COLOUR["rate"], None)
            else:
                self._placeholder(self.ax_alpha, "no IMU data")

        all_axes = self._shown_axes()
        phases = self.app.phases() if self.app.sync is not None else []
        for ax in all_axes:
            shade_phases(ax, phases)
            ax.tick_params(labelbottom=False)         # one time axis at the bottom is enough
        draw_lines(all_axes, self.app.landmark_s(), self.app.user_marks())
        draw_phase_strip(self.ax_strip, phases, (t0, t1), self.app.landmark_s(), self.app.user_marks())
        all_axes[-1].tick_params(labelbottom=True)
        all_axes[-1].set_xlabel("time on the video clock  t [s]", fontsize=9)
        self.ax_strip.set_xlim(t0, t1)
        self.figure.align_ylabels(all_axes)
        self.marker_list.delete(0, "end")
        for annotation in self._sorted_annotations():
            self.marker_list.insert("end", f"{annotation.t_s:7.2f} s   {annotation.label}")

        self._cursor_lines = [ax.axvline(self.cursor_s, color=CURSOR_COLOUR, linewidth=1.2, zorder=5)
                              for ax in all_axes]
        self._shown_index = -1
        self._update_summary()
        self._set_cursor(self.cursor_s)

        if self.reader is None and self.app.track is not None:
            self.info_var.set(f"Video file not found: {self.app.track.source}")
        elif kin is not None and kin.unit == "px":
            self.info_var.set("Units are pixels: enter the printed marker side length (Advanced) to get metres.")
        elif kin is not None:
            self.info_var.set(f"Scale {kin.m_per_px * 1000:.2f} mm/px from the {self.marker_size_mm:g} mm marker "
                              "(valid in the marker plane, motion parallel to the image).")
        else:
            self.info_var.set("")


def _seen_on_grid(track, t_grid: np.ndarray, edge_frames: int = 0) -> np.ndarray:
    """True on the even grid where the marker was seen or only briefly lost (<= MAX_GAP_FRAMES).

    edge_frames: also drop this many frames on each side of a long gap. The smoothed
    derivatives there are bent by the interpolated straight line across the gap."""
    lost = ~track.found
    long_gap = np.zeros(len(lost), bool)
    k = 0
    while k < len(lost):
        if lost[k]:
            end = k
            while end < len(lost) and lost[end]:
                end += 1
            if end - k > MAX_GAP_FRAMES:
                long_gap[max(k - edge_frames, 0):end + edge_frames] = True
            k = end
        else:
            k += 1
    index = np.clip(np.searchsorted(track.t_s, t_grid), 0, len(track.t_s) - 1)
    return ~long_gap[index]
