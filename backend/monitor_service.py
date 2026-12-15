# -*- coding: utf-8 -*-
"""monitor_service.py - background monitoring loop, controlled via the API."""

import threading
import time
from datetime import datetime

import database
database.init_db()  # safety net in case this module is imported before app.py runs init_db()
from tracker import ActivityTracker
from nudge_engine import NudgeEngine
from classifier import ActivityType, Classifier
from popup_manager import popup_manager, desktop_popup_supported
import activity_monitor


class MonitorService:
    def __init__(self):
        self.running = False
        self.thread = None
        self.tracker = None
        self.nudge_engine = None
        self.session_id = None
        self.goal_mode = database.get_setting("goal_mode", "coding")
        self.check_interval = float(database.get_setting("check_interval_seconds", 5))
        self.last_nudge = None
        self.source = "unknown"
        self._stop_flag = threading.Event()
        self._nudge_lock = threading.Lock()

    # -- lifecycle -----------------------------------------------------
    def start(self, goal_mode=None):
        if self.running:
            return {"ok": False, "msg": "Already running"}

        self.goal_mode = goal_mode or database.get_setting("goal_mode", "coding")
        self.check_interval = float(database.get_setting("check_interval_seconds", 5))  # pick up Settings changes
        low = int(database.get_setting("low_threshold_seconds", 120))
        medium = int(database.get_setting("medium_threshold_seconds", 300))
        high = int(database.get_setting("high_threshold_seconds", 600))

        repeat = int(database.get_setting("repeat_nudge_seconds", 600))
        self.tracker = ActivityTracker()
        self.nudge_engine = NudgeEngine(self.tracker, low=low, medium=medium, high=high, repeat=repeat)
        self.source = "simulation" if not activity_monitor.real_detection_available() else "native"
        self.session_id = database.create_session(goal_mode=self.goal_mode, source=self.source)
        self.last_nudge = None
        self.running = True
        self._stop_flag.clear()

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return {"ok": True, "session_id": self.session_id, "source": self.source}

    def stop(self):
        if not self.running:
            return {"ok": False, "msg": "Not running"}
        self._stop_flag.set()
        self.running = False
        popup_manager.close()
        if self.thread:
            self.thread.join(timeout=self.check_interval + 2)
        return self._finalize()

    def _finalize(self):
        self.tracker.finalize_current_window()
        for window_title, data in self.tracker.activities.items():
            if data["time"] > 0:
                database.log_activity(
                    self.session_id, window_title, data.get("process", ""),
                    data["type"].value, data["last_seen"].isoformat(), round(data["time"], 1)
                )
        summary = self.tracker.get_summary()
        rate = database.close_session(
            self.session_id,
            round(summary[ActivityType.PRODUCTIVE], 1),
            round(summary[ActivityType.NEUTRAL], 1),
            round(summary[ActivityType.DISTRACTION], 1),
        )
        result = {
            "ok": True,
            "session_id": self.session_id,
            "productivity_rate": rate,
            "summary": {k.value: round(v, 1) for k, v in summary.items()},
        }
        self.session_id = None
        return result

    # -- loop ------------------------------------------------------------
    def _loop(self):
        while not self._stop_flag.is_set():
            try:
                title, process, src = activity_monitor.get_active_window()
                self.source = src
                self.tracker.record_activity(title, process)

                nudge = self.nudge_engine.check(goal_mode=self.goal_mode)
                if nudge:
                    self._fire_nudge(nudge)
            except Exception:
                pass
            self._stop_flag.wait(self.check_interval)

    # -- nudges ----------------------------------------------------------------
    def _popup_settings(self):
        return {
            "enabled": database.get_setting("desktop_popup", "1") == "1",
            "timeout": float(database.get_setting("popup_timeout_seconds", 20)),
            "sound": database.get_setting("nudge_sound", "1") == "1",
            "snooze_minutes": int(database.get_setting("snooze_minutes", 5)),
        }

    def _fire_nudge(self, nudge):
        """Log the nudge, expose it to the dashboard and show the desktop popup."""
        nudge_id = database.log_nudge(self.session_id, nudge["severity"], nudge["message"], nudge.get("window", ""))
        with self._nudge_lock:
            self.last_nudge = {**nudge, "id": nudge_id, "timestamp": datetime.now().isoformat(), "action": None}
        self.show_desktop_popup(nudge, on_action=lambda action, nid=nudge_id: self.handle_nudge_action(nid, action))

    def show_desktop_popup(self, nudge, on_action, feedback=True):
        cfg = self._popup_settings()
        if not cfg["enabled"]:
            return False
        return popup_manager.show(nudge, on_action, timeout=cfg["timeout"], sound=cfg["sound"],
                                  snooze_minutes=cfg["snooze_minutes"], feedback=feedback)

    def handle_nudge_action(self, nudge_id, action):
        """Apply the user's response to a nudge (from the desktop popup or the dashboard).

        ack              - "Back to work": nothing else to do
        snooze           - silence nudges for the configured number of minutes
        not_distraction  - feedback loop: teach the classifier this window is fine
        timeout          - popup closed itself, no response
        Only the first response to a nudge counts (popup and dashboard can both show it).
        """
        if action not in ("ack", "snooze", "not_distraction", "timeout"):
            return {"ok": False, "msg": "unknown action"}
        with self._nudge_lock:
            nudge = self.last_nudge
            if not nudge or nudge.get("id") != nudge_id:
                database.set_nudge_action(nudge_id, action)
                return {"ok": True, "applied": False}
            if nudge.get("action"):
                return {"ok": True, "applied": False, "msg": "already handled"}
            nudge["action"] = action
        database.set_nudge_action(nudge_id, action)

        learned = None
        if action == "snooze" and self.nudge_engine:
            minutes = int(database.get_setting("snooze_minutes", 5))
            self.nudge_engine.snooze(minutes * 60)
        elif action == "not_distraction":
            pattern = Classifier.derive_pattern(nudge.get("window", ""), nudge.get("process", ""))
            if pattern:
                Classifier.add_override(pattern, ActivityType.PRODUCTIVE.value)
                learned = pattern
                if self.tracker:
                    self.tracker.reclassify_all()
                if self.nudge_engine:
                    self.nudge_engine.reset_streak()
        return {"ok": True, "applied": True, "learned_pattern": learned}

    # -- status ------------------------------------------------------------
    def status(self):
        if not self.running or not self.tracker:
            return {"running": False}

        summary = self.tracker.get_summary()
        total = sum(summary.values())
        prod = summary[ActivityType.PRODUCTIVE]
        dist = summary[ActivityType.DISTRACTION]
        neut = summary[ActivityType.NEUTRAL]

        return {
            "running": True,
            "session_id": self.session_id,
            "source": self.source,
            "goal_mode": self.goal_mode,
            "session_start": self.tracker.session_start.isoformat(),
            "current_window": self.tracker.current_window,
            "current_process": self.tracker.current_process,
            "current_type": self.tracker.activities.get(self.tracker.current_window, {}).get("type", ActivityType.NEUTRAL).value
                if self.tracker.current_window else None,
            "current_duration_seconds": round(self.tracker.get_current_duration(), 1),
            "productive_seconds": round(prod, 1),
            "neutral_seconds": round(neut, 1),
            "distraction_seconds": round(dist, 1),
            "total_seconds": round(total, 1),
            "productivity_pct": round((prod / total) * 100, 1) if total > 0 else 0,
            "distraction_pct": round((dist / total) * 100, 1) if total > 0 else 0,
            "current_method": self.tracker.activities.get(self.tracker.current_window, {}).get("method")
                if self.tracker.current_window else None,
            "distraction_streak_seconds": round(self.tracker.get_distraction_streak(), 1),
            "next_nudge_at_seconds": self.nudge_engine.next_threshold() if self.nudge_engine else None,
            "snoozed": bool(self.nudge_engine and self.nudge_engine.is_snoozed),
            "thresholds": self.nudge_engine.thresholds() if self.nudge_engine else None,
            "timeline": self.tracker.timeline[-300:],
            "top_distractions": self.tracker.get_top_distractions(5),
            "last_nudge": self._nudge_for_status(),
            "desktop_popup_active": self._popup_settings()["enabled"] and desktop_popup_supported(),
        }

    def _nudge_for_status(self):
        with self._nudge_lock:
            if not self.last_nudge:
                return None
            n = dict(self.last_nudge)
        n["age_seconds"] = round((datetime.now() - datetime.fromisoformat(n["timestamp"])).total_seconds(), 1)
        return n


monitor_service = MonitorService()
