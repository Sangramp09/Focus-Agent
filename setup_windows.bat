@echo off
echo ============================================================
echo   FocusAgent - Setup (Windows)
echo ============================================================

python -m venv focusagent_env
call focusagent_env\Scripts\activate.bat

echo Installing dependencies...
pip install --upgrade pip
pip install -r backend\requirements.txt

echo.
echo Setup complete!
echo Run start_windows.bat to launch FocusAgent.
pause
