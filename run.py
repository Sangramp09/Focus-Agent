#!/usr/bin/env python3
"""
run.py - convenience launcher for FocusAgent.

Usage:
    python run.py

This just adds backend/ to the path and starts the Flask app, so you can
run FocusAgent from the project root without cd-ing into backend/.
"""

import os
import sys

BACKEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend")
sys.path.insert(0, BACKEND_DIR)
os.chdir(BACKEND_DIR)

import app  # noqa: E402  (imports and runs backend/app.py's Flask app object)

if __name__ == "__main__":
    app.app.run(debug=False, host="0.0.0.0", port=5000)
