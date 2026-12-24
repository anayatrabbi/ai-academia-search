#!/bin/sh
# Double-click this file to open the app. Keep the window open while you use it.
cd "$(dirname "$0")" && python3 tools/app.py || { echo "Press Enter to close."; read -r _; }
