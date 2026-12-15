# -*- coding: utf-8 -*-
"""
End-to-end unit tests for FocusAgent's backend.

Run with:
    cd backend && python -m pytest ../tests -v
or simply:
    python tests/test_focusagent.py
"""

import os
import sys
import time
import unittest
import tempfile

BACKEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend")
sys.path.insert(0, BACKEND_DIR)


class TestClassifier(unittest.TestCase):
    def setUp(self):
        from classifier import Classifier, ActivityType
        self.Classifier = Classifier
        self.ActivityType = ActivityType

    def test_productive_app(self):
        result = self.Classifier.classify("main.py - Visual Studio Code", "Code.exe")
        self.assertEqual(result, self.ActivityType.PRODUCTIVE)

    def test_distraction_app(self):
        result = self.Classifier.classify("Home / Twitter", "chrome.exe")
        self.assertEqual(result, self.ActivityType.DISTRACTION)

    def test_neutral_app(self):
        result = self.Classifier.classify("Random Untitled Window", "somebinary.exe")
        self.assertEqual(result, self.ActivityType.NEUTRAL)

    def test_domain_beats_generic(self):
        result = self.Classifier.classify("Some Tab", "chrome.exe", url="https://github.com/user/repo")
        self.assertEqual(result, self.ActivityType.PRODUCTIVE)

    def test_distraction_domain(self):
        result = self.Classifier.classify("Some Tab", "chrome.exe", url="https://youtube.com/watch?v=1")
        self.assertEqual(result, self.ActivityType.DISTRACTION)


class TestTracker(unittest.TestCase):
    def test_switch_accumulates_time(self):
        from tracker import ActivityTracker
        from classifier import ActivityType

        t = ActivityTracker()
        t.record_activity("Visual Studio Code", "Code.exe")
        time.sleep(0.2)
        t.record_activity("YouTube", "chrome.exe")
        time.sleep(0.1)
        t.record_activity("Visual Studio Code", "Code.exe")

        self.assertIn("Visual Studio Code", t.activities)
        self.assertIn("YouTube", t.activities)
        self.assertEqual(t.activities["Visual Studio Code"]["type"], ActivityType.PRODUCTIVE)
        self.assertEqual(t.activities["YouTube"]["type"], ActivityType.DISTRACTION)
        self.assertGreater(t.activities["Visual Studio Code"]["time"], 0.15)

    def test_summary_totals(self):
        from tracker import ActivityTracker
        t = ActivityTracker()
        t.record_activity("Visual Studio Code", "Code.exe")
        time.sleep(0.15)
        t.finalize_current_window()
        summary = t.get_summary()
        total = sum(summary.values())
        self.assertGreater(total, 0.1)


class TestNudgeEngine(unittest.TestCase):
    def test_no_nudge_when_productive(self):
        from tracker import ActivityTracker
        from nudge_engine import NudgeEngine

        t = ActivityTracker()
        t.record_activity("Visual Studio Code", "Code.exe")
        engine = NudgeEngine(t, low=0.05, medium=0.1, high=0.2, cooldown=0)
        time.sleep(0.06)
        nudge = engine.check()
        self.assertIsNone(nudge)

    def test_nudge_fires_when_distracted_past_threshold(self):
        from tracker import ActivityTracker
        from nudge_engine import NudgeEngine

        t = ActivityTracker()
        t.record_activity("YouTube", "chrome.exe")
        engine = NudgeEngine(t, low=0.05, medium=0.15, high=0.3, cooldown=0)
        time.sleep(0.08)
        nudge = engine.check()
        self.assertIsNotNone(nudge)
        self.assertEqual(nudge["severity"], "low")


class TestDatabase(unittest.TestCase):
    def setUp(self):
        import database
        self.database = database
        self._tmp_dir = tempfile.mkdtemp()
        self.database.DB_PATH = os.path.join(self._tmp_dir, "test.db")
        self.database.init_db()

    def test_create_and_close_session(self):
        sid = self.database.create_session(goal_mode="coding", source="simulation")
        self.assertIsInstance(sid, int)
        rate = self.database.close_session(sid, productive_seconds=90, neutral_seconds=10, distraction_seconds=30)
        self.assertAlmostEqual(rate, 69.2, delta=1)

        sessions = self.database.get_recent_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["goal_mode"], "coding")

    def test_settings_roundtrip(self):
        self.database.set_setting("goal_mode", "studying")
        self.assertEqual(self.database.get_setting("goal_mode"), "studying")

    def test_log_activity_and_nudge(self):
        sid = self.database.create_session()
        self.database.log_activity(sid, "VS Code", "Code.exe", "productive", "2026-01-01T00:00:00", 120)
        self.database.log_nudge(sid, "low", "test nudge")
        activities = self.database.get_session_activities(sid)
        nudges = self.database.get_recent_nudges()
        self.assertEqual(len(activities), 1)
        self.assertGreaterEqual(len(nudges), 1)


class TestMLEngine(unittest.TestCase):
    def setUp(self):
        import database
        self.database = database
        self._tmp_dir = tempfile.mkdtemp()
        self.database.DB_PATH = os.path.join(self._tmp_dir, "test_ml.db")
        self.database.init_db()

    def _seed_sessions(self, n, base_rate=50):
        for i in range(n):
            sid = self.database.create_session()
            prod = base_rate + i
            self.database.close_session(sid, productive_seconds=prod * 6, neutral_seconds=30, distraction_seconds=(100 - prod) * 6)

    def test_not_enough_data(self):
        from ml_engine import ProductivityML
        ml = ProductivityML()
        trend = ml.predict_trend()
        self.assertFalse(trend["ready"])

    def test_trend_with_enough_data(self):
        from ml_engine import ProductivityML
        self._seed_sessions(6, base_rate=40)
        ml = ProductivityML()
        trend = ml.predict_trend()
        self.assertTrue(trend["ready"])
        self.assertIn(trend["direction"], ("UP", "DOWN", "STABLE"))

    def test_patterns_with_enough_data(self):
        from ml_engine import ProductivityML
        self._seed_sessions(8, base_rate=30)
        ml = ProductivityML()
        patterns = ml.find_patterns()
        self.assertTrue(patterns["ready"])
        self.assertGreater(len(patterns["patterns"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
