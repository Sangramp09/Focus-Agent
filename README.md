# FocusAgent 🎯

**A privacy-first, AI-powered productivity agent that helps you stay on track.**

FocusAgent watches what application/window is active on your computer, classifies each
activity as **Productive**, **Neutral**, or **Distraction**, sends you a **Gentle Nudge**
when you've drifted off-track for too long, and gives you a local ML-powered analytics
dashboard with live charts — all without sending a single byte of your activity data to the cloud.

Everything is stored in a local **SQLite** database on your own machine.

---

## ✨ Features (mapped to project objectives)

| Objective (from project brief) | Where it's implemented |
|---|---|
| Identify & track real-time user activity (window titles, app usage) | `backend/activity_monitor.py`, `backend/tracker.py` |
| Local ML classifier: On-Track vs Off-Track | `backend/ml_classifier.py` (TF-IDF + Naive Bayes, trained locally from `training_data.py`) with keyword rules in `backend/classifier.py` as a safety net; `backend/ml_engine.py` adds Isolation Forest / Linear Regression / K-Means over session history |
| Privacy-first system, local SQLite storage | `backend/database.py` — all data lives in `data/focusagent.db`, nothing leaves the device |
| Non-intrusive "Gentle Nudge" alerts | `backend/nudge_engine.py` (3 tiers at 2 / 5 / 10 min of continuous distraction) + **popup**: `backend/nudge_popup.py` (desktop, Tkinter) and the in-dashboard popup in `frontend/` |
| Feedback loop / adaptive learning | Popup buttons: *Back to work*, *Snooze*, *Not a distraction* (teaches the classifier; see Settings → "What FocusAgent has learned") |
| Analytics dashboard to visualize productivity | `frontend/` — Chart.js charts (bundled locally): live focus line, top distractions, per-session trend with prediction, last 7 days, focus by time of day; personalised insights |

### The nudge popup

When you have been off-track for 2, 5 and 10 minutes (then every 10 min), FocusAgent shows:

1. **A desktop popup** (bottom-right, always on top, never steals keyboard focus, closes itself
   after 20 s, plays one soft sound). It appears even when the dashboard tab is hidden.
2. **A popup inside the dashboard** (plus a browser notification if the desktop popup is turned off).

Buttons: **Back to work**, **Snooze 5 min**, **Not a distraction**. Whichever you answer first
counts. Try it any time from **Settings → Try the nudge popup**.

---
|---|
| Identify & track real-time user activity (window titles, app usage) | `backend/activity_monitor.py`, `backend/tracker.py` |
| Local ML classifier: On-Track vs Off-Track | `backend/classifier.py` (rule-based classifier) + `backend/ml_engine.py` (Isolation Forest / Linear Regression / K-Means over session history) |
| Privacy-first system, local SQLite storage | `backend/database.py` — all data lives in `data/focusagent.db`, nothing leaves the device |
| Non-intrusive "Gentle Nudge" alerts | `backend/nudge_engine.py` — 3-tier alerts at 2 / 5 / 10 minutes off-track |
| Analytics dashboard to visualize productivity | `frontend/` — live dashboard, Analytics tab (ML insights), History tab |

---

## 🏗️ Architecture

```
                 ┌─────────────────────────┐
                 │   activity_monitor.py    │  reads active window every 5s
                 │  (native OS API, or      │  Windows: pywin32 | Linux/macOS/
                 │   Simulation fallback)   │  fallback: built-in simulator
                 └────────────┬─────────────┘
                              │
                 ┌────────────▼─────────────┐
                 │ classifier.py + ml_classifier │  Naive Bayes + rules + your overrides
                 └────────────┬─────────────┘
                              │
                 ┌────────────▼─────────────┐
                 │        tracker.py         │  accumulates time per window
                 └────────────┬─────────────┘
                    ┌─────────┴──────────┐
         ┌──────────▼─────────┐  ┌───────▼────────┐
         │   nudge_engine.py   │  │   database.py   │  SQLite: sessions,
         │ -> nudge_popup.py   │  │  (local only)    │  activity_log, nudges
         └──────────────────────┘  └───────┬────────┘
                                            │
                                 ┌──────────▼──────────┐
                                 │     ml_engine.py      │  Isolation Forest,
                                 │  (3 local ML models)  │  Linear Regression,
                                 └──────────┬────────────┘  K-Means
                                            │
                                 ┌──────────▼──────────┐
                                 │   app.py (Flask API)  │
                                 └──────────┬────────────┘
                                            │
                                 ┌──────────▼──────────┐
                                 │  frontend/ (dashboard)│
                                 └────────────────────────┘
```

---

## 🚀 Quick Start

### Option A — Windows (recommended, gives you *real* window tracking)

```bat
setup_windows.bat      REM one-time setup (creates venv, installs deps)
start_windows.bat       REM launches FocusAgent and opens the dashboard
```

### Option B — macOS / Linux (great for testing/demoing the dashboard & ML)

```bash
chmod +x setup_unix.sh start_unix.sh
./setup_unix.sh
./start_unix.sh
```

> **Note:** Real OS-level window detection (`pywin32`) is Windows-only. On macOS/Linux,
> FocusAgent automatically switches to **Simulation Mode**, which feeds the exact same
> pipeline (tracker → classifier → nudges → SQLite → ML → dashboard) synthetic activity
> data, so every feature can still be demoed end-to-end on any machine. The dashboard
> shows a small "Simulation mode (demo)" pill in the sidebar whenever this is active.

### Option C — Manual setup (any OS)

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r backend/requirements.txt
python run.py
```

Then open **http://localhost:5000** in your browser.

---

## 🖥️ Using the Dashboard

1. **Dashboard tab** — pick a goal mode (Coding / Studying / Writing / Deep Work) and
   click **Start Monitoring**. Your current activity, productivity score, session
   breakdown and live charts update every ~2 seconds. A **Gentle Nudge popup** appears
   automatically if you stay on a distraction too long.
2. **Analytics tab** — charts of your history, personalised insights, the local classifier
   (with a "try it" box), and — once you have a few completed sessions:
   - **Anomaly Detection** (Isolation Forest) — flags unusual sessions
   - **Trend Prediction** (Linear Regression) — is your productivity trending up/down?
   - **Pattern Clusters** (K-Means) — groups your sessions into High/Moderate/Low focus
3. **History tab** — every past session, pulled straight from the local SQLite database.
4. **Settings tab** — nudge thresholds, snooze length, popup on/off, sound, test the popup, and review/undo what FocusAgent learned from you.
5. **About tab** — abstract, objectives and architecture (handy for your presentation).

---

## 🧪 Running the Tests

```bash
cd backend
python -m pytest ../tests -v
```

or simply:

```bash
python tests/test_focusagent.py
```

```bash
python tests/test_focusagent.py       # original 15 tests
python tests/test_new_features.py     # 28 tests: nudge schedule, popup, ML classifier, feedback loop, APIs
```

All 43 tests pass. The nudge schedule tests use a fake clock, so they check the 2 / 5 / 10 minute
timing without waiting.

---

## 📁 Project Structure

```
FocusAgent/
├── backend/
│   ├── app.py               ← Flask entry point (REST API + serves frontend)
│   ├── database.py          ← SQLite schema & helpers (sessions/activity_log/nudges/settings)
│   ├── activity_monitor.py  ← cross-platform active-window reader (+ simulation fallback)
│   ├── classifier.py        ← decision order: your overrides → URL rules → ML model → keyword rules
│   ├── ml_classifier.py     ← TF-IDF + Naive Bayes window classifier (trained locally at start-up)
│   ├── training_data.py     ← labelled window titles used to train it (add your own!)
│   ├── tracker.py           ← per-session time accounting
│   ├── nudge_engine.py      ← Gentle Nudge tiers, snooze, repeat
│   ├── nudge_popup.py       ← the desktop popup window (Tkinter)
│   ├── popup_manager.py     ← launches the popup and reports your choice back
│   ├── monitor_service.py   ← background monitoring thread, wires everything together
│   ├── ml_engine.py         ← Isolation Forest / Linear Regression / K-Means
│   └── requirements.txt
├── frontend/
│   ├── index.html           ← single-page dashboard (5 tabs)
│   └── static/{css,js,vendor}/   ← vendor/ holds Chart.js (bundled, works offline)
├── tests/
│   ├── test_focusagent.py   ← 15 unit tests
│   └── test_new_features.py ← 28 tests for popup / ML classifier / feedback loop / APIs
├── data/                    ← focusagent.db is created here at runtime (gitignored)
├── run.py                   ← convenience launcher (python run.py)
├── setup_windows.bat / start_windows.bat
├── setup_unix.sh / start_unix.sh
└── README.md
```

---

## 🔒 Privacy

- No cloud calls. No external analytics services. No telemetry.
- All activity data (window titles, durations, classifications) stays in
  `data/focusagent.db` on your own disk.
- Delete `data/focusagent.db` at any time to wipe all history.
- The classifier is trained on your machine; nothing is downloaded. Charts use a bundled copy of Chart.js.
- The page asks Google Fonts for its typefaces (no activity data is sent). Offline, it falls back to system fonts.

---

## 🛠️ Tech Stack

- **Backend:** Python, Flask, SQLite
- **ML:** scikit-learn (TF-IDF + Naive Bayes classifier; Isolation Forest, Linear Regression, K-Means), NumPy
- **Frontend:** HTML / CSS / vanilla JavaScript + Chart.js (no build step required)
- **Desktop popup:** Tkinter (ships with Python on Windows/macOS; on Linux install `python3-tk`)
- **OS integration:** pywin32 + psutil (Windows), with automatic fallback elsewhere

---

## 👥 Team FocusAgent
