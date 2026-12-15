#!/usr/bin/env bash
set -e
echo "============================================================"
echo "  FocusAgent - Setup (macOS / Linux)"
echo "============================================================"

python3 -m venv focusagent_env
source focusagent_env/bin/activate

pip install --upgrade pip
pip install -r backend/requirements.txt

echo ""
echo "Setup complete!"
echo "Run ./start_unix.sh to launch FocusAgent."
echo "Note: real window detection is Windows-only (pywin32)."
echo "On macOS/Linux, FocusAgent automatically runs in Simulation Mode"
echo "for demoing the dashboard, ML models and nudges end-to-end."
