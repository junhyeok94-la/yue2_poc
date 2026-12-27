@echo off
cd /d "%~dp0"
echo http://127.0.0.1:7881/
runtime\voice-env\Scripts\python.exe -u chorus\server.py
if errorlevel 1 pause
