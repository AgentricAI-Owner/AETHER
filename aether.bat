@echo off
rem AETHER - double-click launcher (no installation paths required)
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run-aether.ps1" %*
if errorlevel 1 pause
endlocal
