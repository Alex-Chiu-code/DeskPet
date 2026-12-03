@echo off
chcp 65001 >nul
if not exist "%~dp0runtime\venv\Scripts\pythonw.exe" (
  echo 還沒安裝，請先執行「一鍵安裝.bat」。
  pause
  exit /b 1
)
start "" "%~dp0runtime\venv\Scripts\pythonw.exe" "%~dp0main.py"
