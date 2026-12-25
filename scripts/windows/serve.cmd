@echo off
rem Background server for the "KJ-Tools" scheduled task (see app.ps1). Output goes to data\logs\app.log.
rem The task retries every minute, so data\stopped keeps the app down until start.cmd or update.cmd.
cd /d "%~dp0..\..\backend" || exit /b 1
if exist "..\data\stopped" exit /b 0
if not exist "..\data\logs" mkdir "..\data\logs"
set "LOG=..\data\logs\app.log"
if exist "%LOG%" for %%F in ("%LOG%") do if %%~zF gtr 5000000 move /y "%LOG%" "%LOG%.old" >nul
set PYTHONUTF8=1
".venv\Scripts\python.exe" -u -m app.serve >> "%LOG%" 2>&1
