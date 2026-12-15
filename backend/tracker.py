# -*- coding: utf-8 -*-
"""tracker.py - tracks active windows and time spent on each, for one session."""

from datetime import datetime
from classifier import ActivityType, Classifier

MAX_TIMELINE_POINTS = 600


class ActivityTracker:
    """Tracks active windows and time spent on each during a session.

    Besides per-window time it keeps:
      * the *distraction streak* - how long the user has been continuously off-track,
        even if they hop between different distracting windows (YouTube -> Instagram);
        this is what the nudge engine reacts to.
      * a small timeline of focus % over the session, used by the dashboard chart.
    """

    def __init__(self):
        self.current_window = None
        self.current_process = None
        self.window_start_time = None
        self.activities = {}  # key: window_title -> {time, type, process, last_seen, method, confidence, matched}
        self.session_start = datetime.now()
        self.distraction_streak_start = None
        self.timeline = []

    # -- recording -------------------------------------------------------------
    def record_activity(self, window_title, process_name="", url=""):
        current_time = datetime.now()
        key = window_title

        if self.current_window and self.current_window != key:
            time_spent = (current_time - self.window_start_time).total_seconds()
            self.activities[self.current_window]["time"] += time_spent
            self.activities[self.current_window]["last_seen"] = current_time

        if self.current_window != key:
            self.current_window = key
            self.current_process = process_name
            self.window_start_time = current_time

            if key not in self.activities:
                info = Classifier.classify_detailed(window_title, process_name, url)
                self.activities[key] = {
                    "time": 0.0,
                    "type": info["label"],
                    "process": process_name,
                    "last_seen": current_time,
                    "method": info["method"],
                    "confidence": info["confidence"],
                    "matched": info["matched"],
                }

        self._update_streak(current_time)
        self._add_timeline_point(current_time)

    def _update_streak(self, now):
        if self.activities[self.current_window]["type"] == ActivityType.DISTRACTION:
            if self.distraction_streak_start is None:
                self.distraction_streak_start = now
        else:
            self.distraction_streak_start = None

    def _add_timeline_point(self, now):
        summary = self.get_summary()
        total = sum(summary.values())
        pct = round(summary[ActivityType.PRODUCTIVE] / total * 100, 1) if total > 0 else 0.0
        self.timeline.append({
            "t": round((now - self.session_start).total_seconds(), 1),
            "p": pct,
            "type": self.activities[self.current_window]["type"].value,
        })
        if len(self.timeline) > MAX_TIMELINE_POINTS:
            self.timeline = self.timeline[::2]  # keep the whole session, at half the resolution

    # -- queries -----------------------------------------------------------------
    def get_current_duration(self):
        if self.window_start_time:
            return (datetime.now() - self.window_start_time).total_seconds()
        return 0

    def get_distraction_streak(self):
        """Seconds the user has been continuously off-track (0 if currently on-track)."""
        if self.distraction_streak_start:
            return (datetime.now() - self.distraction_streak_start).total_seconds()
        return 0

    def get_summary(self):
        summary = {ActivityType.PRODUCTIVE: 0.0, ActivityType.NEUTRAL: 0.0, ActivityType.DISTRACTION: 0.0}
        for data in self.activities.values():
            summary[data["type"]] += data["time"]
        if self.current_window:
            current_type = self.activities[self.current_window]["type"]
            summary[current_type] += self.get_current_duration()
        return summary

    def get_distraction_time(self):
        total = sum(d["time"] for d in self.activities.values() if d["type"] == ActivityType.DISTRACTION)
        if self.current_window and self.activities[self.current_window]["type"] == ActivityType.DISTRACTION:
            total += self.get_current_duration()
        return total

    def get_top_distractions(self, limit=5):
        """Most time-consuming distracting windows in this session."""
        rows = []
        for title, data in self.activities.items():
            if data["type"] != ActivityType.DISTRACTION:
                continue
            seconds = data["time"]
            if title == self.current_window:
                seconds += self.get_current_duration()
            if seconds > 0:
                rows.append({"title": title, "seconds": round(seconds, 1)})
        rows.sort(key=lambda r: r["seconds"], reverse=True)
        return rows[:limit]

    # -- housekeeping --------------------------------------------------------------
    def finalize_current_window(self):
        """Flush the time of the currently-open window into activities (call before saving)."""
        if self.current_window and self.window_start_time:
            elapsed = self.get_current_duration()
            self.activities[self.current_window]["time"] += elapsed
            self.window_start_time = datetime.now()

    def reclassify_all(self):
        """Re-run the classifier on every window seen this session.

        Called after the user teaches FocusAgent something ("Not a distraction"),
        so the current session's numbers reflect the new preference immediately.
        """
        for title, data in self.activities.items():
            info = Classifier.classify_detailed(title, data.get("process", ""))
            data["type"], data["method"] = info["label"], info["method"]
            data["confidence"], data["matched"] = info["confidence"], info["matched"]
        if self.current_window:
            self._update_streak(datetime.now())
