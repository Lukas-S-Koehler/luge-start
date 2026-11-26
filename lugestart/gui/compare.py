"""Compare window (O4): the same signal of two starts overlaid, aligned on the sync landmark.

Opened from the Analysis tab. Recording A is what the app currently shows; recording B is a
bundle the user picks. The maths is in analysis/compare.py; this file only wires and draws.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from ..analysis.compare import Take, aligned, comparable, make_take, signal_names
from ..io.bundle import is_bundle, load_bundle

COLOUR_A, COLOUR_B = "#005f73", "#ae2012"


def _zscore(v: np.ndarray) -> np.ndarray:
    return (v - np.mean(v)) / (np.std(v) or 1.0)


class CompareWindow:
    def __init__(self, parent: tk.Misc, take_a: Take, initial_dir: str = ".") -> None:
        self.take_a, self.take_b = take_a, None
        self.initial_dir = initial_dir
        self.top = tk.Toplevel(parent)
        self.top.title("Compare two starts")
        self.top.geometry("900x600")

        bar = ttk.Frame(self.top)
        bar.pack(fill="x", padx=8, pady=6)
        ttk.Button(bar, text="Load recording B (bundle)", command=self.load_b).pack(side="left")
        ttk.Label(bar, text="signal").pack(side="left", padx=(14, 2))
        self.signal_var = tk.StringVar(value="")
        self.signal_box = ttk.Combobox(bar, textvariable=self.signal_var, values=signal_names(take_a),
                                       width=30, state="readonly")
        self.signal_box.pack(side="left")
        self.signal_box.bind("<<ComboboxSelected>>", lambda _e: self.draw())
        self.landmark_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="align on sync landmark", variable=self.landmark_var,
                        command=self.draw).pack(side="left", padx=12)
        if self.signal_box["values"]:
            self.signal_box.current(1 if len(self.signal_box["values"]) > 1 else 0)

        self.note_var = tk.StringVar(value="Load a second bundle to compare it with the current recording.")
        ttk.Label(self.top, textvariable=self.note_var, wraplength=860, justify="left").pack(fill="x", padx=8)
        self.figure = Figure(figsize=(8, 4.5), tight_layout=True)
        self.ax = self.figure.add_subplot(1, 1, 1)
        canvas = FigureCanvasTkAgg(self.figure, master=self.top)
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=6)
        self.canvas = canvas
        self.draw()

    def load_b(self) -> None:
        folder = filedialog.askdirectory(title="Open bundle B", initialdir=self.initial_dir, parent=self.top)
        if not folder:
            return
        if not is_bundle(folder):
            self.note_var.set(f"{folder} is not a bundle (no meta.json). Save the recording as a bundle first.")
            return
        try:
            rec = load_bundle(folder)
        except (ValueError, OSError, KeyError) as err:
            self.note_var.set(f"Bundle not opened: {err}")
            return
        self.take_b = make_take(rec.name, rec.track, rec.imu, rec.sync, rec.meta.get("marker_size_mm"))
        both = [n for n in signal_names(self.take_a) if n in signal_names(self.take_b)]
        self.signal_box.configure(values=both)
        if self.signal_var.get() not in both and both:
            self.signal_box.current(0)
        self.draw()

    def draw(self) -> None:
        ax = self.ax
        ax.clear()
        a, b, name = self.take_a, self.take_b, self.signal_var.get()
        if not name:
            self.note_var.set("Recording A has no signals to show.")
            self.canvas.draw_idle()
            return
        notes = []
        use_landmark = self.landmark_var.get()
        if use_landmark and not (a.synced and (b is None or b.synced)):
            use_landmark = False
            notes.append("a recording is not synchronised: aligned on its first frame instead")
        try:
            ta, ya, unit_a = aligned(a, name, use_landmark)
            series = [(a.name, ta, ya, COLOUR_A)]
            unit = unit_a
            if b is not None:
                tb, yb, unit_b = aligned(b, name, use_landmark)
                if not comparable(unit_a, unit_b):
                    ya, yb = _zscore(ya), _zscore(yb)
                    series = [(a.name, ta, ya, COLOUR_A)]
                    unit = "normalised"
                    notes.append(f"units differ ({unit_a} vs {unit_b}, e.g. marker size known in only one): "
                                 "only the shape is compared")
                series.append((b.name, tb, yb, COLOUR_B))
        except ValueError as err:
            self.note_var.set(str(err))
            self.canvas.draw_idle()
            return
        for label, t, y, colour in series:
            ax.plot(t, y, color=colour, linewidth=1.2, label=label)
        if use_landmark:
            ax.axvline(0.0, color="#bb3e03", linestyle="--", linewidth=1.0)
        ax.set_xlabel("time from sync landmark [s]" if use_landmark else "time from first frame [s]")
        ax.set_ylabel(f"{name} [{unit}]")
        ax.legend(loc="upper right", fontsize=8)
        self.note_var.set("; ".join(notes) if notes else (
            "Both starts aligned on their sync landmark (dashed line)." if use_landmark and b is not None else ""))
        self.canvas.draw_idle()
