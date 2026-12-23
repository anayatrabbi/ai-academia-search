@echo off
rem Double-click this file to open the app. Keep the window open while you use it.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3 tools\app.py) else (python tools\app.py)
if errorlevel 1 pause
