@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
if not exist "%~dp0build_windows.bat" (
  echo ERROR: build_windows.bat was not found. Extract the full project ZIP first.
  pause
  exit /b 1
)
call "%~dp0build_windows.bat"
exit /b %errorlevel%
