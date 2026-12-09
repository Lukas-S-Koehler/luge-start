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
        # Drawn as the camera sees it: when the sled travels to the left in the video, the
        # sketch is mirrored so its x arrow points the same way as the sled in the picture.
        flip = travel_sign is not None and travel_sign < 0
        m = (lambda x: 10.0 - x) if flip else (lambda x: x)        # noqa: E731
        d = -1.0 if flip else 1.0
        # Sled: runners with the curved front in the direction of travel, seat, IMU on the seat.
        ax.plot([m(1.2), m(6.6)], [1.2, 1.2], color="#555", linewidth=2.5)
        ax.plot([m(6.6), m(7.2)], [1.2, 1.7], color="#555", linewidth=2.5)
        ax.add_patch(FancyBboxPatch((min(m(1.6), m(6.2)), 1.5), 4.6, 0.55, boxstyle="round,pad=0.05",
                                    color="#c8a46e"))
        ax.add_patch(FancyBboxPatch((min(m(3.5), m(4.2)), 2.1), 0.7, 0.4, boxstyle="round,pad=0.03", color="#444"))
        ox, oy = m(3.85), 2.3
        ax.text(ox, 2.65, "IMU", fontsize=7, ha="center", color="#444")
        ax.plot(ox, oy, "o", color="white", markersize=2)
        ax.add_patch(FancyArrowPatch((ox, oy), (ox + d * 2.6, oy), arrowstyle="-|>", mutation_scale=12,
                                     color=COLOUR["x"], linewidth=1.8))
        ax.text(ox + d * 2.7, oy, "x  travel" if not flip else "travel  x", fontsize=8, va="center",
                ha="left" if not flip else "right", color=COLOUR["x"])
        ax.add_patch(FancyArrowPatch((ox, oy), (ox, oy + 2.2), arrowstyle="-|>", mutation_scale=12,
                                     color=COLOUR["z"], linewidth=1.8))
        ax.text(ox - d * 0.15, oy + 2.1, "z  up", fontsize=8, va="center", ha="right" if not flip else "left",
                color=COLOUR["z"])
        # Nose up = the front (travel side) rises: the arc runs from x towards z on the travel side.
        arc = (5, 60) if not flip else (120, 175)
        ax.add_patch(Arc((ox, oy), 2.4, 2.4, theta1=arc[0], theta2=arc[1], color=COLOUR["pitch"], linewidth=1.4))
        ax.text(ox + d * 1.25, oy + 1.15, "\u03b8 +  (nose up)\n\u03c9_y = d\u03b8/dt", fontsize=7,
                ha="left" if not flip else "right", color=COLOUR["pitch"])
        if travel_sign is None:
            note = "Open a recording to see the travel direction."
        else:
            arrow = "← to the left" if travel_sign < 0 else "→ to the right"
            note = f"Drawn as in the video: the sled travels {arrow}."
            if imu_forward:
                note += f"\nIMU sensor axis {imu_forward} = x (found by the sync)."
        ax.text(0.2, 0.75, note, fontsize=7.5, va="top", color=COLOUR["caption"])
        self.canvas.draw_idle()
