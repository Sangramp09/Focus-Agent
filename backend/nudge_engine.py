# -*- coding: utf-8 -*-
"""nudge_engine.py - Gentle Nudge alerts based on continuous off-track time.

How it decides
--------------
The engine watches the tracker's *distraction streak* (continuous time off-track,
across any distracting windows) and fires one nudge per tier:

    low     after `low`    seconds  (default 2 min)  - a soft heads-up
    medium  after `medium` seconds  (default 5 min)  - a firmer reminder
    high    after `high`   seconds  (default 10 min) - then repeats every `repeat` seconds

Each tier fires once per streak. Getting back on track resets the streak, so the
next distraction starts again from the low tier. The user can also snooze nudges.
"""

from datetime import datetime, timedelta


class NudgeEngine:
    """Generates a 'Gentle Nudge' when the user has been distracted too long."""

    TIERS = ("low", "medium", "high")

    def __init__(self, tracker, low=120, medium=300, high=600, cooldown=30, repeat=600):
        self.tracker = tracker
        self.low = low
        self.medium = medium
        self.high = high
        self.cooldown = cooldown      # minimum seconds between two nudges
        self.repeat = repeat          # after 'high', nudge again this often while still distracted
        self.last_nudge_time = None
        self.snooze_until = None
        self._fired = set()
        self._streak_id = None        # identifies the current streak (its start time)
        self._last_high_time = None

    # -- user actions ------------------------------------------------------------
    def snooze(self, seconds):
        self.snooze_until = datetime.now() + timedelta(seconds=seconds)

    def reset_streak(self):
        """Forget which tiers were fired (used when the user says 'this is not a distraction')."""
        self._fired.clear()
        self._streak_id = None
        self._last_high_time = None

    @property
    def is_snoozed(self):
        return bool(self.snooze_until and datetime.now() < self.snooze_until)

    # -- helpers for the dashboard -------------------------------------------
    def thresholds(self):
        return {"low": self.low, "medium": self.medium, "high": self.high}

    def next_threshold(self):
        """Seconds of off-track time at which the next nudge will fire (None if only repeats remain)."""
        for tier in self.TIERS:
            if tier not in self._fired:
                return self.thresholds()[tier]
        return None

    # -- main check (called every monitoring tick) -------------------------------
    def check(self, goal_mode="coding"):
        streak = self.tracker.get_distraction_streak()
        start = self.tracker.distraction_streak_start

        if streak <= 0 or start is None:
            self.reset_streak()           # back on track
            return None

        if start != self._streak_id:      # a new distraction streak began
            self._streak_id = start
            self._fired.clear()
            self._last_high_time = None

        now = datetime.now()
        if self.is_snoozed:
            return None
        if self.last_nudge_time and (now - self.last_nudge_time).total_seconds() < self.cooldown:
            return None

        tier = self._due_tier(streak, now)
        if tier is None:
            return None

        self.last_nudge_time = now
        window = self.tracker.current_window or ""
        minutes = max(1, int(streak // 60))
        messages = {
            "low": f"You're drifting from {goal_mode}. Want to switch back?",
            "medium": f"{minutes}+ minutes off-track. Ready to refocus on {goal_mode}?",
            "high": f"{minutes}+ minutes off-track. Let's get back to {goal_mode}!",
        }
        return {
            "severity": tier,
            "message": messages[tier],
            "window": window,
            "process": self.tracker.current_process or "",
            "streak_seconds": round(streak),
        }

    def _due_tier(self, streak, now):
        thresholds = self.thresholds()
        # highest tier whose threshold has been crossed and not fired yet
        for tier in reversed(self.TIERS):
            if streak >= thresholds[tier] and tier not in self._fired:
                # firing a higher tier also retires the lower ones - never send 'low' after 'medium'
                for lower in self.TIERS[: self.TIERS.index(tier) + 1]:
                    self._fired.add(lower)
                if tier == "high":
                    self._last_high_time = now
                return tier
        # still distracted after the 'high' nudge: repeat it every `repeat` seconds
        if "high" in self._fired and self._last_high_time and self.repeat:
            if (now - self._last_high_time).total_seconds() >= self.repeat:
                self._last_high_time = now
                return "high"
        return None
