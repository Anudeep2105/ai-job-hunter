@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 (
  echo.
  echo AI Job Hunter installation did not complete.
  pause
  exit /b 1
)
exit /b 0
