@echo off
call focusagent_env\Scripts\activate.bat
echo Starting FocusAgent...
echo Dashboard will be available at http://localhost:5000
start http://localhost:5000
python run.py
pause
