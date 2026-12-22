@echo off
REM Local use on this computer (for the shared server see README.md)
cd /d "%~dp0"
start "" http://127.0.0.1:5000
python app.py
pause
