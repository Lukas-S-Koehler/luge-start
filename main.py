"""Application entry point: python main.py [bundle_folder]

With a bundle folder (for example samples/synthetic_start) the app opens it at start.
"""
import sys

from lugestart.gui import run_app

if __name__ == "__main__":
    run_app(sys.argv[1] if len(sys.argv) > 1 else None)
