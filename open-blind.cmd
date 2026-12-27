@echo off
cd /d "%~dp0"
runtime\voice-env\Scripts\python.exe -u -X utf8 chorus\blind\server.py --open
if errorlevel 1 pause
