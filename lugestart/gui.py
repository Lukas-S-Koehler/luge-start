"""Tkinter application (requirement M4).

Status: SKELETON. It opens a window with the two tabs the course asks for.
Everything inside the tabs is still to do. Learn the widgets from
notebooks/02_Tkinter_GUI.ipynb (tabs: step 6, embedded plot: step 5).
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk


def run_app() -> None:
    window = tk.Tk()
    window.title("Luge Start")
    window.geometry("1000x700")

    notebook = ttk.Notebook(window)
    notebook.pack(fill="both", expand=True, padx=10, pady=10)

    measurement_tab = ttk.Frame(notebook)
    analysis_tab = ttk.Frame(notebook)
    notebook.add(measurement_tab, text="Measurement")
    notebook.add(analysis_tab, text="Analysis")

    ttk.Label(measurement_tab, text="Measurement: synchronised signals go here (M4)").pack(pady=20)
    ttk.Label(analysis_tab, text="Analysis: optional (O4, O5, O6)").pack(pady=20)

    window.mainloop()
