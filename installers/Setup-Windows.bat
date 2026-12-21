@echo off
setlocal
powershell.exe -NoProfile -STA -ExecutionPolicy RemoteSigned -File "%~dp0install_windows.ps1"
if errorlevel 1 (
  echo Setup stopped. Check internet access and the setup instructions.
  pause
  exit /b 1
)
endlocal
