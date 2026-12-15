# -*- coding: utf-8 -*-
"""popup_manager.py - shows the desktop nudge popup and reports the user's choice back.

The popup (nudge_popup.py) runs in a separate process; a small helper thread waits
for it to close, reads the one-line JSON result and calls `on_action(action)`.
If Tkinter or a display is not available the manager simply reports that - the
dashboard popup still works, so a nudge is never lost.
"""

import importlib.util
import json
import os
import platform
import subprocess
import sys
import threading

POPUP_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nudge_popup.py")
CREATE_NO_WINDOW = 0x08000000  # Windows: don't flash a console window for the popup process


def desktop_popup_supported():
    """True if a Tk window can plausibly be shown on this machine."""
    if importlib.util.find_spec("tkinter") is None:
        return False
    if platform.system() in ("Windows", "Darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


class PopupManager:
    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self.last_error = None

    def show(self, nudge, on_action, timeout=20, sound=True, snooze_minutes=5, feedback=True):
        """Open the popup for `nudge`. Returns True if the popup process was started."""
        if not desktop_popup_supported():
            self.last_error = "Desktop popup not available on this machine (no Tkinter / display)."
            return False

        cmd = [sys.executable, POPUP_SCRIPT,
               "--severity", nudge.get("severity", "low"),
               "--message", nudge.get("message", ""),
               "--window", nudge.get("window", ""),
               "--timeout", str(timeout),
               "--snooze-minutes", str(snooze_minutes),
               "--sound", "1" if sound else "0"]
        if not feedback:
            cmd.append("--no-feedback")

        kwargs = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True}
        if sys.platform == "win32":
            kwargs["creationflags"] = CREATE_NO_WINDOW

        with self._lock:
            self._terminate_locked()  # a newer nudge replaces an older popup still on screen
            try:
                proc = subprocess.Popen(cmd, **kwargs)
            except Exception as exc:
                self.last_error = f"Could not start popup: {exc}"
                return False
            self._proc = proc

        threading.Thread(target=self._wait, args=(proc, on_action, timeout), daemon=True).start()
        return True

    def _wait(self, proc, on_action, timeout):
        try:
            out, err = proc.communicate(timeout=timeout + 30)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
        action = None
        for line in reversed((out or "").strip().splitlines()):
            try:
                action = json.loads(line).get("action")
                break
            except ValueError:
                continue
        if action == "unavailable":
            self.last_error = (out or err or "popup unavailable").strip()[:200]
            return
        if action is None:
            # closed from outside (replaced by a newer popup) or crashed
            if proc.returncode and proc.returncode > 0:  # negative = we terminated it ourselves
                self.last_error = (err or "").strip()[-200:] or f"popup exited with code {proc.returncode}"
            action = "timeout"
        else:
            self.last_error = None
        try:
            on_action(action)
        except Exception:
            pass

    def _terminate_locked(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass
        self._proc = None

    def close(self):
        with self._lock:
            self._terminate_locked()


popup_manager = PopupManager()
