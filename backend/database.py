# -*- coding: utf-8 -*-
"""
database.py
Local SQLite persistence layer for FocusAgent.

This is the single source of truth for the project's data:
- sessions          : one row per monitoring session (start/stop)
- activity_log      : one row per window/app segment observed during a session
- nudges            : one row per gentle-nudge alert (+ how the user responded)
- classifier_overrides : "learned preferences" from the nudge feedback loop
- settings          : simple key/value app settings (goal mode, thresholds, etc.)

Using SQLite keeps the whole project privacy-first and local: no cloud
services, no external database server, just a single .db file on disk.
"""

import sqlite3
import os
import threading
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "focusagent.db")

_lock = threading.Lock()


def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create tables if they do not already exist."""
    with _lock:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                start_time TEXT NOT NULL,
                end_time TEXT,
                goal_mode TEXT DEFAULT 'coding',
                productive_seconds REAL DEFAULT 0,
                neutral_seconds REAL DEFAULT 0,
                distraction_seconds REAL DEFAULT 0,
                productivity_rate REAL DEFAULT 0,
                source TEXT DEFAULT 'windows'
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                window_title TEXT,
                process_name TEXT,
                activity_type TEXT,
                started_at TEXT,
                duration_seconds REAL DEFAULT 0,
                FOREIGN KEY (session_id) REFERENCES sessions (id) ON DELETE CASCADE
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS nudges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                timestamp TEXT NOT NULL,
                severity TEXT,
                message TEXT,
                window_title TEXT,
                action TEXT,
                FOREIGN KEY (session_id) REFERENCES sessions (id) ON DELETE CASCADE
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS classifier_overrides (
                pattern TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        conn.commit()

        # Migration: databases created by older versions have no window_title /
        # action columns on `nudges`. Add them in place so existing history is kept.
        existing_cols = {r[1] for r in cur.execute("PRAGMA table_info(nudges)").fetchall()}
        for col in ("window_title", "action"):
            if col not in existing_cols:
                cur.execute(f"ALTER TABLE nudges ADD COLUMN {col} TEXT")
        conn.commit()

        # Seed default settings the first time the DB is created
        defaults = {
            "goal_mode": "coding",
            "check_interval_seconds": "5",
            "low_threshold_seconds": "120",
            "medium_threshold_seconds": "300",
            "high_threshold_seconds": "600",
            "repeat_nudge_seconds": "600",   # re-nudge this often if still distracted after the 'high' nudge
            "snooze_minutes": "5",
            "desktop_popup": "1",            # native always-on-top popup (Tkinter)
            "popup_timeout_seconds": "20",   # popup closes itself after this long
            "nudge_sound": "1",
        }
        for k, v in defaults.items():
            cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        conn.commit()
        conn.close()


def get_setting(key, default=None):
    conn = get_connection()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key, value):
    with _lock:
        conn = get_connection()
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
        conn.commit()
        conn.close()


def create_session(goal_mode="coding", source="windows"):
    with _lock:
        conn = get_connection()
        cur = conn.execute(
            "INSERT INTO sessions (start_time, goal_mode, source) VALUES (?, ?, ?)",
            (datetime.now().isoformat(), goal_mode, source),
        )
        conn.commit()
        session_id = cur.lastrowid
        conn.close()
        return session_id


def close_session(session_id, productive_seconds, neutral_seconds, distraction_seconds):
    total = productive_seconds + neutral_seconds + distraction_seconds
    rate = round((productive_seconds / total) * 100, 1) if total > 0 else 0
    with _lock:
        conn = get_connection()
        conn.execute(
            """UPDATE sessions
               SET end_time = ?, productive_seconds = ?, neutral_seconds = ?,
                   distraction_seconds = ?, productivity_rate = ?
               WHERE id = ?""",
            (datetime.now().isoformat(), productive_seconds, neutral_seconds,
             distraction_seconds, rate, session_id),
        )
        conn.commit()
        conn.close()
    return rate


def log_activity(session_id, window_title, process_name, activity_type, started_at, duration_seconds):
    with _lock:
        conn = get_connection()
        conn.execute(
            """INSERT INTO activity_log
               (session_id, window_title, process_name, activity_type, started_at, duration_seconds)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (session_id, window_title, process_name, activity_type, started_at, duration_seconds),
        )
        conn.commit()
        conn.close()


def log_nudge(session_id, severity, message, window_title=""):
    """Store a nudge and return its row id (used to match the user's response later)."""
    with _lock:
        conn = get_connection()
        cur = conn.execute(
            "INSERT INTO nudges (session_id, timestamp, severity, message, window_title) VALUES (?, ?, ?, ?, ?)",
            (session_id, datetime.now().isoformat(), severity, message, window_title),
        )
        conn.commit()
        nudge_id = cur.lastrowid
        conn.close()
        return nudge_id


def set_nudge_action(nudge_id, action):
    """Record how the user responded: ack | snooze | not_distraction | timeout."""
    with _lock:
        conn = get_connection()
        conn.execute("UPDATE nudges SET action = ? WHERE id = ?", (action, nudge_id))
        conn.commit()
        conn.close()


# ---------------------------------------------------------------------------
# Classifier overrides ("learned preferences" from the nudge feedback loop)
# ---------------------------------------------------------------------------
def get_overrides():
    conn = get_connection()
    rows = conn.execute("SELECT pattern, label, created_at FROM classifier_overrides ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_override(pattern, label):
    with _lock:
        conn = get_connection()
        conn.execute(
            "INSERT INTO classifier_overrides (pattern, label, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT(pattern) DO UPDATE SET label = excluded.label",
            (pattern.strip().lower(), label, datetime.now().isoformat()),
        )
        conn.commit()
        conn.close()


def delete_override(pattern):
    with _lock:
        conn = get_connection()
        cur = conn.execute("DELETE FROM classifier_overrides WHERE pattern = ?", (pattern.strip().lower(),))
        conn.commit()
        conn.close()
        return cur.rowcount > 0


def get_recent_sessions(limit=30):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM sessions WHERE end_time IS NOT NULL ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_session_activities(session_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM activity_log WHERE session_id = ? ORDER BY duration_seconds DESC",
        (session_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_recent_nudges(limit=20):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM nudges ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_completed_sessions_for_ml(limit=200):
    """Return sessions with a total time > 60s, oldest first, for ML training."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT * FROM sessions
           WHERE end_time IS NOT NULL
             AND (productive_seconds + neutral_seconds + distraction_seconds) > 60
           ORDER BY id ASC LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Analytics helpers (used by the dashboard charts + personalised insights)
# ---------------------------------------------------------------------------
def get_top_distractions(limit=5, days=None):
    """Distraction windows ranked by total time, across stored history."""
    sql = ("SELECT window_title, SUM(duration_seconds) AS seconds FROM activity_log "
           "WHERE activity_type = 'distraction' ")
    params = []
    if days:
        sql += "AND started_at >= datetime('now', ?) "
        params.append(f"-{int(days)} days")
    sql += "GROUP BY window_title ORDER BY seconds DESC LIMIT ?"
    params.append(limit)
    conn = get_connection()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_nudge_stats():
    """Number of nudges per severity and how users responded to them."""
    conn = get_connection()
    sev = conn.execute("SELECT severity, COUNT(*) AS n FROM nudges GROUP BY severity").fetchall()
    act = conn.execute("SELECT COALESCE(action, 'none') AS action, COUNT(*) AS n FROM nudges GROUP BY action").fetchall()
    conn.close()
    return {"by_severity": {r["severity"]: r["n"] for r in sev},
            "by_action": {r["action"]: r["n"] for r in act}}
