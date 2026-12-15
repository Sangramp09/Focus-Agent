# -*- coding: utf-8 -*-
"""
activity_monitor.py

Provides get_active_window() -> (window_title, process_name, source)

Real detection:
  - Windows : uses pywin32 (win32gui/win32process) + psutil, exactly the
              approach the original project used.
  - Linux   : tries `xdotool` (if installed) to read the active window.
  - macOS   : tries AppleScript via `osascript` to read the frontmost app.

Simulation fallback:
  If none of the above are available (e.g. this machine has no GUI, or the
  required OS libraries aren't installed), FocusAgent automatically falls
  back to a built-in activity simulator so the rest of the pipeline
  (tracking, nudges, ML, dashboard) can still be demonstrated end-to-end.
  The dashboard clearly labels this as "Simulation Mode".
"""

import platform
import random
import subprocess
import shutil

_SYSTEM = platform.system()

# ---------------------------------------------------------------------------
# Try to set up a real, OS-native window reader
# ---------------------------------------------------------------------------
_real_reader = None

if _SYSTEM == "Windows":
    try:
        import win32gui
        import win32process
        import psutil

        def _windows_reader():
            hwnd = win32gui.GetForegroundWindow()
            title = win32gui.GetWindowText(hwnd)
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            try:
                process_name = psutil.Process(pid).name()
            except Exception:
                process_name = "unknown"
            return title or "Desktop", process_name

        _real_reader = _windows_reader
    except Exception:
        _real_reader = None

elif _SYSTEM == "Linux":
    if shutil.which("xdotool"):
        def _linux_reader():
            title = subprocess.check_output(
                ["xdotool", "getactivewindow", "getwindowname"],
                stderr=subprocess.DEVNULL, timeout=2
            ).decode("utf-8", "ignore").strip()
            return title or "Desktop", "unknown"
        _real_reader = _linux_reader

elif _SYSTEM == "Darwin":
    if shutil.which("osascript"):
        def _mac_reader():
            script = (
                'tell application "System Events" to get name of '
                'first application process whose frontmost is true'
            )
            proc = subprocess.check_output(
                ["osascript", "-e", script], stderr=subprocess.DEVNULL, timeout=2
            ).decode("utf-8", "ignore").strip()
            return proc or "Desktop", proc or "unknown"
        _real_reader = _mac_reader


def real_detection_available():
    return _real_reader is not None


# ---------------------------------------------------------------------------
# Simulation source (used automatically when no OS reader is available)
# ---------------------------------------------------------------------------
_SIM_ACTIVITIES = [
    ("Visual Studio Code - main.py", "Code.exe", 6),
    ("Stack Overflow - python list comprehension", "chrome.exe", 3),
    ("GitHub - focusagent repo", "chrome.exe", 3),
    ("Terminal - npm run build", "WindowsTerminal.exe", 3),
    ("YouTube - lofi beats to study to", "chrome.exe", 2),
    ("Instagram", "chrome.exe", 2),
    ("WhatsApp Web", "chrome.exe", 1),
    ("File Explorer", "explorer.exe", 1),
    ("Notion - Project Notes", "Notion.exe", 2),
    ("Reddit - r/programming", "chrome.exe", 2),
]

_sim_state = {"current": None, "ticks_left": 0}


def _simulated_reader():
    if _sim_state["ticks_left"] <= 0 or _sim_state["current"] is None:
        title, process, weight = random.choice(_SIM_ACTIVITIES)
        _sim_state["current"] = (title, process)
        _sim_state["ticks_left"] = weight
    _sim_state["ticks_left"] -= 1
    return _sim_state["current"]


def get_active_window():
    """Return (window_title, process_name, source) where source is
    'windows' | 'linux' | 'macos' | 'simulation'.
    """
    if _real_reader is not None:
        try:
            title, process = _real_reader()
            src = {"Windows": "windows", "Linux": "linux", "Darwin": "macos"}.get(_SYSTEM, "native")
            return title, process, src
        except Exception:
            pass
    title, process = _simulated_reader()
    return title, process, "simulation"
