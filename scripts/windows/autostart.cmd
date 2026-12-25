@echo off
rem Double-click launcher: runs app.ps1 with the "autostart" action. ASCII only, see app.ps1 for details.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0app.ps1" autostart %*
set "RESULT=%ERRORLEVEL%"
if not defined CI pause
exit /b %RESULT%
