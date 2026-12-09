"""Synchronised video in the Measurement tab (requirement O1).

A small player next to the measurement plots: the frame at the cursor, a time
slider, play/pause and frame steps. The app draws a matching vertical line in
its plots (on_cursor callback), and a click in a plot moves the video there.
The full player with markers stays in the Analysis tab; this panel only needs
the video and the frame times, so it works before and after synchronisation
(the plots are on the video clock once synchronised).
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk
from typing import Callable

import cv2
from PIL import Image, ImageTk

from ..models import MarkerTrack
from ..vision.video import VideoReader, frame_index_at

PANEL_WIDTH_PX = 360
PANEL_HEIGHT_PX = 270          # placeholder size before a video is loaded (4:3)
TIME_LABEL_CHARS = 38
TICK_MS = 33


class VideoPanel:
    def __init__(self, parent, window: tk.Misc, get_track: Callable[[], MarkerTrack | None],
                 on_cursor: Callable[[float], None]) -> None:
        self.window, self.get_track, self.on_cursor = window, get_track, on_cursor
        self.reader: VideoReader | None = None
        self.cursor_s = 0.0
        self.playing = False
        self._photo = None
        self._shown = -1

        self.frame = ttk.LabelFrame(parent, text="Synchronised video")
        # Every widget here keeps a fixed size. If a label grows or shrinks (a longer time
        # text, "marker lost" appearing), the panel changes width, the plots next to it are
        # resized and redrawn on every frame and the whole tab shakes during playback.
        self._blank = ImageTk.PhotoImage(Image.new("RGB", (PANEL_WIDTH_PX, PANEL_HEIGHT_PX), "#dddddd"))
        self.image_label = ttk.Label(self.frame, image=self._blank, text="no video loaded",
                                     compound="center", anchor="center")
        self.image_label.pack(padx=4, pady=4)
        row = ttk.Frame(self.frame)
        row.pack(fill="x", padx=4)
        ttk.Button(row, text="<", width=3, command=lambda: self.step(-1)).pack(side="left")
        self.play_button = ttk.Button(row, text="Play", width=6, command=self.toggle_play)
        self.play_button.pack(side="left", padx=2)
        ttk.Button(row, text=">", width=3, command=lambda: self.step(1)).pack(side="left")
        self.time_var = tk.StringVar(value="")
        ttk.Label(self.frame, textvariable=self.time_var, width=TIME_LABEL_CHARS,
                  font="TkFixedFont", anchor="w").pack(anchor="w", padx=4)
        self.slider_var = tk.DoubleVar(value=0.0)
        self.slider = ttk.Scale(self.frame, from_=0.0, to=1.0, variable=self.slider_var,
                                command=self._on_slider)
        self.slider.pack(fill="x", padx=4, pady=(2, 2))
        ttk.Label(self.frame, text="Click a plot to jump there.\nThe orange line in the plots is this frame.",
                  justify="left", foreground="#555").pack(anchor="w", padx=4, pady=(0, 4))

    # ---- data ---------------------------------------------------------------

    def refresh(self) -> None:
        """Open the current video (if it changed) and fit the slider to it."""
        track = self.get_track()
        source = track.source if track is not None else None
        if self.reader is not None and self.reader.path != source:
            self.reader.close()
            self.reader, self._shown = None, -1
        if self.reader is None and source:
            try:
                self.reader = VideoReader(source)
            except ValueError as err:
                self.image_label.configure(image=self._blank, text=str(err))
        if track is None:
            self.image_label.configure(image=self._blank, text="no video loaded")
            return
        t0, t1 = float(track.t_s[0]), float(track.t_s[-1])
        self.slider.configure(from_=t0, to=max(t1, t0 + 1e-3))
        self.set_cursor(min(max(self.cursor_s, t0), t1), notify=False)

    # ---- cursor and playback -----------------------------------------------

    def set_cursor(self, t_s: float, notify: bool = True, from_slider: bool = False) -> None:
        track = self.get_track()
        if track is None:
            return
        self.cursor_s = min(max(t_s, float(track.t_s[0])), float(track.t_s[-1]))
        if not from_slider:
            self.slider_var.set(self.cursor_s)
        index = frame_index_at(track.t_s, self.cursor_s)
        lost = "" if track.found[index] else "marker lost"
        self.time_var.set(f"t={self.cursor_s:6.2f} s  frame {index:4d}  {lost:<11}")
        self._show(index, track)
        if notify:
            self.on_cursor(self.cursor_s)

    def _show(self, index: int, track: MarkerTrack) -> None:
        if self.reader is None or index == self._shown:
            return
        image = self.reader.frame(index)
        if image is None:
            return
        self._shown = index
        h, w = image.shape[:2]
        scale = PANEL_WIDTH_PX / w
        image = cv2.resize(image, (PANEL_WIDTH_PX, int(h * scale)))
        if track.found[index]:                       # ring on the tracked marker
            centre = (int(track.x_px[index] * scale), int(track.y_px[index] * scale))
            cv2.circle(image, centre, 12, (0, 200, 0), 2)
        self._photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)))
        self.image_label.configure(image=self._photo, text="")

    def _on_slider(self, value: str) -> None:
        self._stop()
        self.set_cursor(float(value), from_slider=True)

    def step(self, frames: int) -> None:
        track = self.get_track()
        if track is None:
            return
        self._stop()
        index = min(max(frame_index_at(track.t_s, self.cursor_s) + frames, 0), len(track.t_s) - 1)
        self.set_cursor(float(track.t_s[index]))

    def toggle_play(self) -> None:
        if self.playing:
            self._stop()
            return
        track = self.get_track()
        if track is None:
            return
        if self.cursor_s >= float(track.t_s[-1]) - 1e-6:
            self.set_cursor(float(track.t_s[0]))
        self.playing = True
        self.play_button.configure(text="Pause")
        self._t0, self._cursor0 = time.monotonic(), self.cursor_s
        self._tick()

    def _stop(self) -> None:
        self.playing = False
        self.play_button.configure(text="Play")

    def _tick(self) -> None:
        track = self.get_track()
        if not self.playing or track is None:
            return
        target = self._cursor0 + (time.monotonic() - self._t0)
        self.set_cursor(target)
        if target >= float(track.t_s[-1]):
            self._stop()
            return
        self.window.after(TICK_MS, self._tick)
