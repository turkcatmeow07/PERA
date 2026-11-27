@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv-build\Scripts\python.exe" (
  py -3 -m venv .venv-build
  if errorlevel 1 exit /b 1
  ".venv-build\Scripts\python.exe" -m pip install -r requirements.txt -r requirements-build.txt
  if errorlevel 1 exit /b 1
)
".venv-build\Scripts\python.exe" main.py
