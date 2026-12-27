@echo off
cd /d "%~dp0"
runtime\voice-env\Scripts\python.exe -u -X utf8 studio\server.py --open
if errorlevel 1 pause
