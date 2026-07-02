@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
uv run --no-dev python scripts\register_windows_task.py %*
pause
