@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================
echo             PERA - ENVIRONMENT CHECK
echo ================================================
echo Project folder: %CD%
echo.
where py 2>nul
where python 2>nul
py -3 --version 2>nul
python --version 2>nul
for %%F in (main.py requirements.txt requirements-build.txt build_windows.bat paketle_exe.bat packaging\pera.spec assets\pear\sprites\manifest.json tools\smoke_ui.py) do (
  if exist "%%F" (echo [OK] %%F) else (echo [MISSING] %%F)
)
echo.
if exist ".venv-build\Scripts\python.exe" (
  ".venv-build\Scripts\python.exe" --version
  ".venv-build\Scripts\python.exe" -m pip show PySide6-Essentials
) else (
  echo [INFO] Build environment has not been created yet.
)
echo.
echo This check does not create an EXE.
pause
