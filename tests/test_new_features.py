# -*- coding: utf-8 -*-
"""
Tests for the nudge popup, corrected nudge schedule, local ML classifier,
feedback loop ("Not a distraction"), and the new analytics / classifier APIs.

Run with:
    python tests/test_new_features.py
"""

import datetime as real_dt
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

BACKEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend")
sys.path.insert(0, BACKEND_DIR)

import database  # noqa: E402


def fresh_db():
    """Point the app at a brand-new temporary database."""
    path = os.path.join(tempfile.mkdtemp(), "test.db")
    database.DB_PATH = path
    database.init_db()
    from classifier import Classifier
    Classifier.reload_overrides()
    return path


class FakeClock:
    """Lets tests move time forward without sleeping."""
    def __init__(self):
        self.now = real_dt.datetime(2026, 1, 1, 10, 0, 0)

    def advance(self, seconds):
        self.now += real_dt.timedelta(seconds=seconds)

    @property
    def datetime_cls(self):
        clock = self

        class _DT(real_dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return clock.now
        return _DT


class TestNudgeSchedule(unittest.TestCase):
    """The README promises nudges at 2 / 5 / 10 minutes - make sure that is what happens."""

    def setUp(self):
        fresh_db()
        import tracker, nudge_engine
        self.clock = FakeClock()
        cls = self.clock.datetime_cls
        self._patches = [mock.patch.object(tracker, "datetime", cls), mock.patch.object(nudge_engine, "datetime", cls)]
        for p in self._patches:
            p.start()
        self.tracker = tracker.ActivityTracker()
        self.engine = nudge_engine.NudgeEngine(self.tracker, low=120, medium=300, high=600, cooldown=30, repeat=600)

    def tearDown(self):
        for p in self._patches:
            p.stop()

    def run_minutes(self, minutes, window):
        """Tick every 5 s like the monitor does; `window` is a function(second) -> (title, process)."""
        fired = []
        for sec in range(0, int(minutes * 60), 5):
            self.tracker.record_activity(*window(sec))
            nudge = self.engine.check()
            if nudge:
                fired.append((round(sec / 60, 1), nudge["severity"]))
            self.clock.advance(5)
        return fired

    def test_fires_at_2_5_10_minutes_then_repeats(self):
        fired = self.run_minutes(32, lambda s: ("Funny Cats - YouTube", "chrome.exe"))
        self.assertEqual(fired, [(2.0, "low"), (5.0, "medium"), (10.0, "high"), (20.0, "high"), (30.0, "high")])

    def test_hopping_between_distracting_windows_does_not_reset_streak(self):
        hop = lambda s: ("YouTube video", "chrome.exe") if (s // 40) % 2 == 0 else ("Instagram", "chrome.exe")
        fired = self.run_minutes(6, hop)
        self.assertEqual(fired, [(2.0, "low"), (5.0, "medium")])

    def test_working_resets_the_streak(self):
        def window(s):
            return ("main.py - Visual Studio Code", "Code.exe") if 60 <= s < 120 else ("YouTube", "chrome.exe")
        fired = self.run_minutes(5, window)
        # off-track 0-60s, work 60-120s, off-track again from 120s -> first nudge 2 min after that (at 4:00)
        self.assertEqual(fired, [(4.0, "low")])

    def test_snooze_silences_nudges(self):
        self.engine.snooze(10 * 60)
        fired = self.run_minutes(9, lambda s: ("YouTube", "chrome.exe"))
        self.assertEqual(fired, [])

    def test_never_sends_low_after_medium(self):
        # app was idle-checked late: streak is already past 'medium' at the first check
        self.tracker.record_activity("YouTube", "chrome.exe")
        self.clock.advance(310)
        self.tracker.record_activity("YouTube", "chrome.exe")
        self.assertEqual(self.engine.check()["severity"], "medium")
        self.clock.advance(60)
        self.assertIsNone(self.engine.check())


class TestMLClassifier(unittest.TestCase):
    # Realistic titles that are not copy-pasted from the training data.
    CASES = [
        ("server.js - backend - Visual Studio Code", "Code.exe", "productive"),
        ("Dijkstra Algorithm - GeeksforGeeks - Google Chrome", "chrome.exe", "productive"),
        ("Operating System Notes - Google Docs - Google Chrome", "chrome.exe", "productive"),
        ("Pull Requests - GitHub - Google Chrome", "chrome.exe", "productive"),
        ("Hibernate ORM Documentation - Google Chrome", "chrome.exe", "productive"),
        ("MainActivity.kt - Android Studio", "studio64.exe", "productive"),
        ("Top 10 IPL Moments - YouTube - Google Chrome", "chrome.exe", "distraction"),
        ("Instagram - Google Chrome", "chrome.exe", "distraction"),
        ("Stranger Things - Netflix - Microsoft Edge", "msedge.exe", "distraction"),
        ("(5) WhatsApp - Google Chrome", "chrome.exe", "distraction"),
        ("Funniest Memes of the Week : r/memes - Reddit - Google Chrome", "chrome.exe", "distraction"),
        ("Lofi Girl - Spotify", "Spotify.exe", "distraction"),
        ("Flipkart: Big Billion Days - Google Chrome", "chrome.exe", "distraction"),
        ("Documents", "explorer.exe", "neutral"),
        ("Calculator", "CalculatorApp.exe", "neutral"),
        ("New Tab - Google Chrome", "chrome.exe", "neutral"),
        ("Task Manager", "Taskmgr.exe", "neutral"),
        ("Settings", "SystemSettings.exe", "neutral"),
        ("Google Meet - Google Chrome", "chrome.exe", "neutral"),
    ]

    def setUp(self):
        fresh_db()
        from classifier import Classifier
        self.C = Classifier

    def test_accuracy_on_realistic_titles(self):
        wrong = [(t, y, self.C.classify(t, p).value) for t, p, y in self.CASES if self.C.classify(t, p).value != y]
        self.assertLessEqual(len(wrong), 1, f"too many wrong: {wrong}")

    def test_no_false_distractions_on_neutral_windows(self):
        for title, process, expected in self.CASES:
            if expected == "neutral":
                self.assertNotEqual(self.C.classify(title, process).value, "distraction", title)

    def test_detailed_reports_method_and_confidence(self):
        info = self.C.classify_detailed("Netflix - Google Chrome", "chrome.exe")
        self.assertEqual(info["label"].value, "distraction")
        self.assertEqual(info["method"], "ml")
        self.assertGreaterEqual(info["confidence"], 0.6)

    def test_keyword_rules_still_back_up_the_model(self):
        info = self.C.classify_detailed("notes.txt - Notepad++ ", "")
        self.assertIn(info["method"], ("ml", "rules", "default"))

    def test_override_wins_over_model(self):
        self.assertEqual(self.C.classify("Lofi Beats - YouTube", "chrome.exe").value, "distraction")
        self.C.add_override("youtube", "productive")
        info = self.C.classify_detailed("Lofi Beats - YouTube", "chrome.exe")
        self.assertEqual((info["label"].value, info["method"]), ("productive", "override"))

    def test_derive_pattern(self):
        self.assertEqual(self.C.derive_pattern("Funny Cats - YouTube - Google Chrome", "chrome.exe"), "youtube")
        self.assertEqual(self.C.derive_pattern("Some Game Window", "mygame.exe"), "mygame")
        self.assertEqual(self.C.derive_pattern("Daily Standup Notes - Acme Wiki - Google Chrome", "chrome.exe"), "acme wiki")

    def test_model_info(self):
        from ml_classifier import model
        info = model.info()
        self.assertGreater(info["training_samples"], 200)
        self.assertEqual(sorted(info["classes"]), ["distraction", "neutral", "productive"])


class TestFeedbackLoop(unittest.TestCase):
    """What happens when the user answers a nudge."""

    def setUp(self):
        fresh_db()
        database.set_setting("desktop_popup", "0")  # no real popup in unit tests
        from monitor_service import MonitorService
        from tracker import ActivityTracker
        from nudge_engine import NudgeEngine
        self.svc = MonitorService()
        self.svc.tracker = ActivityTracker()
        self.svc.nudge_engine = NudgeEngine(self.svc.tracker, low=1, medium=2, high=3)
        self.svc.session_id = database.create_session("coding", "test")
        self.svc.tracker.record_activity("Funny Cats - YouTube - Google Chrome", "chrome.exe")
        self.nudge = {"severity": "low", "message": "m", "window": "Funny Cats - YouTube - Google Chrome", "process": "chrome.exe"}
        self.svc._fire_nudge(self.nudge)
        self.nid = self.svc.last_nudge["id"]

    def action_in_db(self):
        return database.get_recent_nudges(5)[0]["action"]

    def test_nudge_is_logged_with_id_and_window(self):
        row = database.get_recent_nudges(5)[0]
        self.assertEqual(row["id"], self.nid)
        self.assertEqual(row["window_title"], self.nudge["window"])
        self.assertIsNone(row["action"])

    def test_snooze_action(self):
        result = self.svc.handle_nudge_action(self.nid, "snooze")
        self.assertTrue(result["applied"])
        self.assertTrue(self.svc.nudge_engine.is_snoozed)
        self.assertEqual(self.action_in_db(), "snooze")

    def test_ack_action(self):
        self.svc.handle_nudge_action(self.nid, "ack")
        self.assertEqual(self.action_in_db(), "ack")
        self.assertFalse(self.svc.nudge_engine.is_snoozed)

    def test_not_a_distraction_teaches_classifier_and_rescues_session(self):
        from classifier import Classifier
        self.assertGreater(self.svc.tracker.get_distraction_streak(), -1)
        result = self.svc.handle_nudge_action(self.nid, "not_distraction")
        self.assertEqual(result["learned_pattern"], "youtube")
        self.assertEqual(Classifier.classify("Another Video - YouTube", "chrome.exe").value, "productive")
        self.assertEqual(self.svc.tracker.get_distraction_streak(), 0)
        self.assertEqual(database.get_overrides()[0]["pattern"], "youtube")

    def test_only_first_response_counts(self):
        self.svc.handle_nudge_action(self.nid, "ack")
        again = self.svc.handle_nudge_action(self.nid, "snooze")
        self.assertFalse(again["applied"])
        self.assertFalse(self.svc.nudge_engine.is_snoozed)
        self.assertEqual(self.action_in_db(), "ack")

    def test_unknown_action_rejected(self):
        self.assertFalse(self.svc.handle_nudge_action(self.nid, "explode")["ok"])

    def test_status_exposes_nudge_for_dashboard_popup(self):
        self.svc.running = True
        status = self.svc.status()
        self.assertEqual(status["last_nudge"]["id"], self.nid)
        self.assertIn("age_seconds", status["last_nudge"])
        self.assertIsNone(status["last_nudge"]["action"])


class TestPopupManager(unittest.TestCase):
    def test_unsupported_machine_returns_false(self):
        import popup_manager
        with mock.patch.object(popup_manager, "desktop_popup_supported", return_value=False):
            mgr = popup_manager.PopupManager()
            self.assertFalse(mgr.show({"severity": "low", "message": "x"}, on_action=lambda a: None))
            self.assertIn("not available", mgr.last_error)

    def test_reports_user_choice_from_popup_process(self):
        import popup_manager, threading
        got, done = [], threading.Event()
        fake = mock.Mock()
        fake.communicate.return_value = ('{"action": "snooze"}\n', "")
        fake.returncode = 0
        fake.poll.return_value = 0
        with mock.patch.object(popup_manager, "desktop_popup_supported", return_value=True), \
             mock.patch.object(popup_manager.subprocess, "Popen", return_value=fake) as popen:
            mgr = popup_manager.PopupManager()
            ok = mgr.show({"severity": "high", "message": "hello", "window": "w"},
                          on_action=lambda a: (got.append(a), done.set()), timeout=7, snooze_minutes=3)
            self.assertTrue(ok)
            self.assertTrue(done.wait(3))
        self.assertEqual(got, ["snooze"])
        cmd = popen.call_args[0][0]
        self.assertIn("nudge_popup.py", cmd[1])
        self.assertEqual(cmd[cmd.index("--severity") + 1], "high")
        self.assertEqual(cmd[cmd.index("--timeout") + 1], "7")

    @unittest.skipUnless(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"), "needs a machine without a display")
    def test_popup_script_fails_gracefully_without_display(self):
        import subprocess
        out = subprocess.run([sys.executable, os.path.join(BACKEND_DIR, "nudge_popup.py"), "--timeout", "1"],
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(out.returncode, 3)
        self.assertEqual(json.loads(out.stdout.strip().splitlines()[-1])["action"], "unavailable")


class TestDatabaseMigration(unittest.TestCase):
    def test_old_database_is_upgraded_without_losing_data(self):
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, start_time TEXT, end_time TEXT, goal_mode TEXT,
                productive_seconds REAL DEFAULT 0, neutral_seconds REAL DEFAULT 0, distraction_seconds REAL DEFAULT 0,
                productivity_rate REAL DEFAULT 0, source TEXT);
            CREATE TABLE nudges (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, timestamp TEXT, severity TEXT, message TEXT);
            INSERT INTO sessions (start_time, goal_mode) VALUES ('2026-01-01T10:00:00', 'coding');
            INSERT INTO nudges (session_id, timestamp, severity, message) VALUES (1, '2026-01-01T10:05:00', 'low', 'old nudge');
        """)
        conn.commit(); conn.close()
        database.DB_PATH = path
        database.init_db()
        database.init_db()  # safe to run twice
        conn = sqlite3.connect(path)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(nudges)")}
        self.assertTrue({"window_title", "action"} <= cols)
        self.assertEqual(conn.execute("SELECT message FROM nudges").fetchone()[0], "old nudge")
        conn.close()


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fresh_db()
        database.set_setting("desktop_popup", "0")
        import app as app_module
        cls.client = app_module.app.test_client()

    def setUp(self):
        fresh_db()
        database.set_setting("desktop_popup", "0")

    def test_test_nudge_endpoint(self):
        r = self.client.post("/api/nudge/test", json={"severity": "high"}).get_json()
        self.assertTrue(r["ok"])
        self.assertEqual(r["nudge"]["severity"], "high")
        self.assertTrue(r["nudge"]["test"])
        self.assertFalse(r["desktop_popup_shown"])  # popup switched off in settings
        self.assertEqual(database.get_recent_nudges(5), [])  # a test never pollutes history

    def test_nudge_action_endpoint_ignores_unknown_nudge(self):
        r = self.client.post("/api/nudge/999/action", json={"action": "ack"}).get_json()
        self.assertTrue(r["ok"])
        self.assertFalse(r["applied"])

    def test_settings_accept_new_keys(self):
        self.client.post("/api/settings", json={"snooze_minutes": "9", "desktop_popup": "0", "evil": "x"})
        s = self.client.get("/api/settings").get_json()
        self.assertEqual(s["snooze_minutes"], "9")
        self.assertNotIn("evil", s)

    def test_classifier_endpoints(self):
        r = self.client.post("/api/classifier/test", json={"title": "Netflix", "process": "chrome.exe"}).get_json()
        self.assertEqual(r["label"], "distraction")
        info = self.client.get("/api/classifier/info?benchmark=1").get_json()
        self.assertIn("naive_bayes", info["cv_accuracy_on_seed_data"])
        database.add_override("netflix", "neutral")
        self.assertEqual(len(self.client.get("/api/classifier/info").get_json()["learned_preferences"]), 1)
        self.client.post("/api/classifier/overrides/delete", json={"pattern": "netflix"})
        self.assertEqual(self.client.get("/api/classifier/info").get_json()["learned_preferences"], [])

    def test_analytics_summary_with_and_without_data(self):
        empty = self.client.get("/api/analytics/summary").get_json()
        self.assertEqual(empty["sessions"], [])
        self.assertEqual(len(empty["daily"]), 7)
        sid = database.create_session("coding", "test")
        database.log_activity(sid, "Instagram", "chrome.exe", "distraction", real_dt.datetime.now().isoformat(), 300)
        database.close_session(sid, 600, 60, 300)
        data = self.client.get("/api/analytics/summary").get_json()
        self.assertEqual(len(data["sessions"]), 1)
        self.assertEqual(data["top_distractions"][0]["window_title"], "Instagram")
        self.assertTrue(any("Instagram" in i for i in data["insights"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
