@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

rem --- Guvenlik: derleme/test sirasinda Pera'nin bilgisayari kapatmasi kilitli ---
set "PERA_BLOCK_OS_SHUTDOWN=1"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PIP_NO_INPUT=1"
set "PYTHONUNBUFFERED=1"

>build.log echo Pera build log
>>build.log echo Klasor: %CD%

echo.
echo ================================================
echo              PERA - DERLEME
echo ================================================
echo Klasor: %CD%
echo.

set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY goto :nopython
%PY% -c "import sys; sys.exit(0 if (sys.version_info[:2] >= (3, 10) and sys.maxsize > 2**32) else 1)"
if errorlevel 1 goto :nopython

echo [1/7] Sanal ortam hazirlaniyor...
if not exist ".venv-build\Scripts\python.exe" (
  %PY% -m venv .venv-build
  if errorlevel 1 goto :fail
)
if not exist ".venv-build\Scripts\python.exe" goto :fail
call ".venv-build\Scripts\activate.bat"
python -m pip install --upgrade pip >nul 2>nul

echo [2/7] Bagimliliklar kuruluyor... (ayrinti: pip-install.log)
python -m pip install --disable-pip-version-check --no-input --prefer-binary --log pip-install.log -r requirements.txt -r requirements-build.txt
if errorlevel 1 goto :fail
>>build.log echo Bagimliliklar kuruldu.

echo [3/7] Testler calisiyor... (bilgisayar kapatma komutu kilitli)
python -m unittest discover -s tests
if errorlevel 1 goto :fail
>>build.log echo Testler gecti.

echo [4/7] Arayuz duman testi (ekransiz)...
if "%SKIP_SMOKE%"=="1" (
  echo     atlandi, SKIP_SMOKE=1
) else (
  set "QT_QPA_PLATFORM=offscreen"
  python tools\smoke_ui.py
  if errorlevel 1 goto :smokefail
  set "QT_QPA_PLATFORM="
)
>>build.log echo Arayuz duman testi gecti.

echo [5/7] Simgeler uretiliyor...
python tools\make_icons.py
if errorlevel 1 goto :fail

if not exist "build" mkdir "build"
set "VER="
python -c "from pera.brand import APP_VERSION; print(APP_VERSION)" > "build\_app_version.txt"
if errorlevel 1 goto :fail
set /p VER=<"build\_app_version.txt"
del "build\_app_version.txt" >nul 2>nul
if not defined VER goto :fail
if not exist "dist-installer" mkdir "dist-installer"

echo [6/7] Uygulama paketleniyor, birkac dakika surebilir...
python -m PyInstaller --noconfirm --clean packaging\pera.spec
if errorlevel 1 goto :fail
if not exist "dist\Pera\Pera.exe" goto :fail
>>build.log echo PyInstaller paketi hazir.

echo [7/7] Kurulum paketi hazirlaniyor...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC (
  "%ISCC%" /DAppVersion=%VER% packaging\installer.iss
  if errorlevel 1 goto :fail
  echo     Kurulum dosyasi: dist-installer\Pera-Setup-%VER%.exe
) else (
  echo     Kurulum dosyasi uretilmedi. Yalnizca program klasoru var: dist\Pera\Pera.exe
  echo     Pera'nin Uygulamalar listesinde gorunmesi icin kurulum dosyasi gerekir, bunun icin Inno Setup 6 lazim.
  echo     Kurmak icin su komutu calistir: winget install JRSoftware.InnoSetup
  echo     Ya da https://jrsoftware.org/isdl.php adresinden indir. Sonra paketle_exe.bat dosyasini yeniden calistir.
  >>build.log echo Kurulum dosyasi uretilmedi: Inno Setup 6 bulunamadi.
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\Pera\*' -DestinationPath 'dist-installer\Pera-tasinabilir-%VER%.zip' -Force"
>>build.log echo Derleme tamamlandi.
echo.
echo ================================================
echo   TAMAM
echo   Calistirilabilir : dist\Pera\Pera.exe
if defined ISCC echo   Kurulum dosyasi  : dist-installer\Pera-Setup-%VER%.exe
echo   Tasinabilir zip  : dist-installer\Pera-tasinabilir-%VER%.zip
echo ================================================
echo.
pause
exit /b 0

:nopython
echo.
echo 64 bit Python 3.10 veya uzeri bulunamadi. https://www.python.org/downloads/ adresinden kur,
echo kurarken "Add python.exe to PATH" kutusunu isaretle.
pause
exit /b 1

:smokefail
>>build.log echo Arayuz duman testi basarisiz.
echo.
echo Arayuz duman testi basarisiz oldu. Yukaridaki hata metnini kopyalayip gonder.
echo Gecici olarak atlamak icin: set SKIP_SMOKE=1 ve tekrar calistir.
pause
exit /b 1

:fail
>>build.log echo Derleme basarisiz.
echo.
echo Derleme basarisiz oldu. Yukaridaki hata metnini kopyalayip gonder.
echo (build.log ve pip-install.log dosyalarina da bakabilirsin.)
pause
exit /b 1
