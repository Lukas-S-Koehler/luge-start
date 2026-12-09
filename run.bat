@echo off
rem Creates .venv on first run, installs the core requirements, opens the app on the example bundle.
rem requirements.txt is pinned for Python 3.10-3.12; Python 3.13+ uses requirements-py313.txt.
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto run
echo Creating virtual environment...
py -3.10 -m venv .venv 2>nul || py -3 -m venv .venv 2>nul || python -m venv .venv
if errorlevel 1 (
    echo Could not create the environment. Install Python 3.10 from python.org ^(tick "Add python.exe to PATH"^).
    exit /b 1
)
set REQ=requirements.txt
.venv\Scripts\python -c "import sys; sys.exit(sys.version_info[:2] <= (3, 12))" && set REQ=requirements-py313.txt
.venv\Scripts\python -m pip install -r %REQ% || exit /b 1
:run
.venv\Scripts\python main.py samples\synthetic_start
