"""Coordinate-system sketch under the video (Measurement tab).

Answers "which way is x?" before anyone reads a plot: a side view of the sled with the
axes every plot uses (x = direction of travel, z = up, pitch theta positive nose-up), and
which way the sled travels in this camera view. Fixed size, drawn once per redraw.
"""
from __future__ import annotations

import tkinter as tk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Arc, FancyArrowPatch, FancyBboxPatch

from .plotting import COLOUR


class FrameSketch:
    def __init__(self, parent: tk.Misc) -> None:
        self.figure = Figure(figsize=(3.6, 2.1), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=parent)
        self.widget = self.canvas.get_tk_widget()
        self.refresh(None, None)

    def refresh(self, travel_sign: int | None, imu_forward: str | None) -> None:
        fig = self.figure
        fig.clear()
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 6)
        ax.axis("off")
        ax.text(0.2, 5.65, "Coordinate system of all plots (sled frame)", fontsize=8, fontweight="bold",
                va="top", color=COLOUR["caption"])
        # Sled: runners, seat, IMU on the seat.
        ax.plot([1.2, 6.6], [1.2, 1.2], color="#555", linewidth=2.5)
        ax.plot([6.6, 7.2], [1.2, 1.7], color="#555", linewidth=2.5)
        ax.add_patch(FancyBboxPatch((1.6, 1.5), 4.6, 0.55, boxstyle="round,pad=0.05", color="#c8a46e"))
        ax.add_patch(FancyBboxPatch((3.5, 2.1), 0.7, 0.4, boxstyle="round,pad=0.03", color="#444"))
        ax.text(3.85, 2.65, "IMU", fontsize=7, ha="center", color="#444")
        ax.plot(3.85, 2.3, "o", color="white", markersize=2)
        ox, oy = 3.85, 2.3
        ax.add_patch(FancyArrowPatch((ox, oy), (ox + 2.6, oy), arrowstyle="-|>", mutation_scale=12,
                                     color=COLOUR["x"], linewidth=1.8))
        ax.text(ox + 2.7, oy, "x  travel", fontsize=8, va="center", color=COLOUR["x"])
        ax.add_patch(FancyArrowPatch((ox, oy), (ox, oy + 2.2), arrowstyle="-|>", mutation_scale=12,
                                     color=COLOUR["z"], linewidth=1.8))
        ax.text(ox + 0.15, oy + 2.1, "z  up", fontsize=8, va="center", color=COLOUR["z"])
        ax.add_patch(Arc((ox, oy), 2.4, 2.4, theta1=5, theta2=60, color=COLOUR["pitch"], linewidth=1.4))
        ax.text(ox + 1.25, oy + 1.15, "θ +  (nose up)\nω_y = dθ/dt", fontsize=7,
                color=COLOUR["pitch"])
        if travel_sign is None:
            note = "Open a recording to see the travel direction."
        else:
            arrow = "← to the left" if travel_sign < 0 else "→ to the right"
            note = f"In this video the sled travels {arrow}."
            if imu_forward:
                note += f"\nIMU sensor axis {imu_forward} = x (found by the sync)."
        ax.text(0.2, 0.75, note, fontsize=7.5, va="top", color=COLOUR["caption"])
        self.canvas.draw_idle()
