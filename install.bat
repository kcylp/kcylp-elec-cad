@echo off
rem kcylp electrical drawing skill - one-click installer (Windows)
rem Usage: double-click install.bat, or run: install.bat [-Target claude] [-SkillsDir D:\skills]
setlocal
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
if errorlevel 1 (
  echo.
  echo Install FAILED - see messages above.
  pause
  exit /b 1
)
echo.
pause
