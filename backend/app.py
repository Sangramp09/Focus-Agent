# -*- coding: utf-8 -*-
"""
app.py - FocusAgent backend entry point.

Run with:  python app.py
Then open: http://localhost:5000

Single command starts the Flask web server; monitoring itself is started/
stopped from the dashboard UI (POST /api/monitor/start and /api/monitor/stop),
or automatically via /api/monitor/start called from the frontend on first load
if AUTO_START is enabled below.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_from_directory

import database

database.init_db()  # must run before monitor_service is imported (it reads settings at import time)

from datetime import datetime, timedelta

import activity_monitor
import ml_classifier
from classifier import Classifier
from monitor_service import monitor_service
from popup_manager import popup_manager, desktop_popup_supported
from ml_engine import ProductivityML

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")

app = Flask(__name__, static_folder=None)
ml = ProductivityML()


# ---------------------------------------------------------------------------
# Frontend (static single-page app)
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path):
    return send_from_directory(FRONTEND_DIR, path)


# ---------------------------------------------------------------------------
# Monitor control
# ---------------------------------------------------------------------------
@app.route("/api/monitor/start", methods=["POST"])
def start_monitor():
    body = request.get_json(silent=True) or {}
    goal_mode = body.get("goal_mode")
    result = monitor_service.start(goal_mode=goal_mode)
    return jsonify(result)


@app.route("/api/monitor/stop", methods=["POST"])
def stop_monitor():
    result = monitor_service.stop()
    return jsonify(result)


@app.route("/api/status", methods=["GET"])
def status():
    return jsonify(monitor_service.status())


@app.route("/api/system-info", methods=["GET"])
def system_info():
    return jsonify({
        "real_detection_available": activity_monitor.real_detection_available(),
        "platform": activity_monitor._SYSTEM,
        "desktop_popup_supported": desktop_popup_supported(),
        "desktop_popup_error": popup_manager.last_error,
    })


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------
@app.route("/api/history", methods=["GET"])
def history():
    limit = int(request.args.get("limit", 30))
    return jsonify(database.get_recent_sessions(limit=limit))


@app.route("/api/history/<int:session_id>/activities", methods=["GET"])
def session_activities(session_id):
    return jsonify(database.get_session_activities(session_id))


@app.route("/api/nudges", methods=["GET"])
def nudges():
    limit = int(request.args.get("limit", 20))
    return jsonify(database.get_recent_nudges(limit=limit))


@app.route("/api/nudge/<int:nudge_id>/action", methods=["POST"])
def nudge_action(nudge_id):
    """The user responded to a nudge from the dashboard popup."""
    body = request.get_json(silent=True) or {}
    return jsonify(monitor_service.handle_nudge_action(nudge_id, body.get("action", "")))


@app.route("/api/nudge/test", methods=["POST"])
def nudge_test():
    """Show a sample nudge (desktop popup + dashboard popup) without waiting for a distraction."""
    body = request.get_json(silent=True) or {}
    severity = body.get("severity") if body.get("severity") in ("low", "medium", "high") else "low"
    goal = monitor_service.goal_mode
    messages = {
        "low": f"You're drifting from {goal}. Want to switch back?",
        "medium": f"5+ minutes off-track. Ready to refocus on {goal}?",
        "high": f"10+ minutes off-track. Let's get back to {goal}!",
    }
    nudge = {"severity": severity, "message": messages[severity], "window": "Sample window - this is only a test",
             "process": "", "test": True}
    shown = monitor_service.show_desktop_popup(nudge, on_action=lambda action: None, feedback=False)
    return jsonify({"ok": True, "nudge": nudge, "desktop_popup_shown": bool(shown),
                    "desktop_popup_error": None if shown else popup_manager.last_error})


# ---------------------------------------------------------------------------
# Classifier (local ML model + learned preferences)
# ---------------------------------------------------------------------------
@app.route("/api/classifier/info", methods=["GET"])
def classifier_info():
    info = ml_classifier.model.info(with_benchmark=request.args.get("benchmark") == "1")
    info["learned_preferences"] = database.get_overrides()
    return jsonify(info)


@app.route("/api/classifier/test", methods=["POST"])
def classifier_test():
    body = request.get_json(silent=True) or {}
    result = Classifier.classify_detailed(body.get("title", ""), body.get("process", ""))
    result["label"] = result["label"].value
    return jsonify(result)


@app.route("/api/classifier/overrides/delete", methods=["POST"])
def classifier_override_delete():
    body = request.get_json(silent=True) or {}
    removed = database.delete_override(body.get("pattern", ""))
    Classifier.reload_overrides()
    return jsonify({"ok": removed})


# ---------------------------------------------------------------------------
# Analytics dashboard data (charts + personalised insights)
# ---------------------------------------------------------------------------
def _build_insights(sessions, by_hour, top_distractions, nudge_stats, trend):
    insights = []
    if trend.get("ready"):
        insights.append({"UP": "Your focus trend is improving - keep the momentum.",
                         "DOWN": "Your focus has been slipping lately. Try shorter sessions with a clear goal.",
                         "STABLE": "Your focus is steady across sessions."}[trend["direction"]])
    ranked = [h for h in by_hour if h["sessions"] >= 1]
    if len(sessions) >= 3 and ranked:
        best = max(ranked, key=lambda h: h["avg_rate"])
        insights.append(f"You focus best around {best['hour']:02d}:00 ({best['avg_rate']}% average). "
                        "Schedule your hardest work then.")
    if top_distractions:
        top = top_distractions[0]
        insights.append(f"Your biggest time sink is \"{top['window_title']}\" - {round(top['seconds'] / 60, 1)} min in total. "
                        "Close it before you start a session.")
    acks = nudge_stats["by_action"].get("ack", 0)
    total = sum(nudge_stats["by_severity"].values())
    if total:
        insights.append(f"{total} nudges so far; {acks} of them got you back to work.")
    if not insights:
        insights.append("Run a few monitoring sessions and personalised insights will appear here.")
    insights.append("Tip: take a 5-minute break every hour to sustain focus.")
    return insights


@app.route("/api/analytics/summary", methods=["GET"])
def analytics_summary():
    sessions = list(reversed(database.get_recent_sessions(limit=60)))  # oldest first
    trend = ml.predict_trend()

    session_rows = [{
        "id": s["id"], "start": s["start_time"], "rate": s["productivity_rate"],
        "productive_min": round(s["productive_seconds"] / 60, 1),
        "distraction_min": round(s["distraction_seconds"] / 60, 1),
    } for s in sessions]

    today = datetime.now().date()
    days = {(today - timedelta(days=i)).isoformat(): {"productive": 0.0, "neutral": 0.0, "distraction": 0.0}
            for i in range(6, -1, -1)}
    hours = {}
    for s in sessions:
        try:
            start = datetime.fromisoformat(s["start_time"])
        except ValueError:
            continue
        day = days.get(start.date().isoformat())
        if day is not None:
            day["productive"] += s["productive_seconds"] / 60
            day["neutral"] += s["neutral_seconds"] / 60
            day["distraction"] += s["distraction_seconds"] / 60
        hours.setdefault(start.hour, []).append(s["productivity_rate"])

    daily = [{"date": d, **{k: round(v, 1) for k, v in vals.items()}} for d, vals in days.items()]
    by_hour = [{"hour": h, "sessions": len(r), "avg_rate": round(sum(r) / len(r), 1)} for h, r in sorted(hours.items())]
    top_distractions = database.get_top_distractions(5)
    nudge_stats = database.get_nudge_stats()

    return jsonify({
        "sessions": session_rows,
        "predicted_next": trend.get("predicted") if trend.get("ready") else None,
        "daily": daily,
        "by_hour": by_hour,
        "top_distractions": top_distractions,
        "nudges": nudge_stats,
        "insights": _build_insights(sessions, by_hour, top_distractions, nudge_stats, trend),
    })


# ---------------------------------------------------------------------------
# ML Analytics
# ---------------------------------------------------------------------------
@app.route("/api/ml", methods=["GET"])
def ml_results():
    current = monitor_service.status()
    current_session = {
        "productive_seconds": current.get("productive_seconds", 0),
        "distraction_seconds": current.get("distraction_seconds", 0),
        "neutral_seconds": current.get("neutral_seconds", 0),
    } if current.get("running") else {"productive_seconds": 0, "distraction_seconds": 0, "neutral_seconds": 0}

    return jsonify(ml.get_results(current_session))


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
SETTING_KEYS = ["goal_mode", "check_interval_seconds", "low_threshold_seconds",
                "medium_threshold_seconds", "high_threshold_seconds", "repeat_nudge_seconds",
                "snooze_minutes", "desktop_popup", "popup_timeout_seconds", "nudge_sound"]


@app.route("/api/settings", methods=["GET"])
def get_settings():
    keys = SETTING_KEYS
    return jsonify({k: database.get_setting(k) for k in keys})


@app.route("/api/settings", methods=["POST"])
def update_settings():
    body = request.get_json(silent=True) or {}
    for k, v in body.items():
        if k in SETTING_KEYS:
            database.set_setting(k, v)
    return jsonify({"ok": True})


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  FocusAgent - Privacy-First AI Productivity Agent")
    print("=" * 60)
    print(f"  Detection mode : {'Native OS' if activity_monitor.real_detection_available() else 'Simulation (demo mode)'}")
    print(f"  Database       : {database.DB_PATH}")
    print("  Dashboard      : http://localhost:5000")
    print("=" * 60 + "\n")
    app.run(debug=False, host="0.0.0.0", port=5000)
