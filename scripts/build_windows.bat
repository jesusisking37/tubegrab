@echo off
setlocal
cd /d "%~dp0\.."

echo.
echo  Building TubeGrab for Windows
echo  -----------------------------
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo Python is not installed or not on PATH.
    echo Install it from https://www.python.org/downloads/ and tick "Add Python to PATH".
    pause
    exit /b 1
)

if not exist .venv (
    echo Creating a virtual environment...
    python -m venv .venv
    if errorlevel 1 goto :failed
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
if errorlevel 1 goto :failed

python -m PyInstaller --noconfirm --clean packaging\tubegrab.spec
if errorlevel 1 goto :failed

python -m PyInstaller --noconfirm --clean --distpath dist\single packaging\tubegrab-onefile.spec
if errorlevel 1 goto :failed

echo.
echo  Done!
echo   Folder app:  dist\TubeGrab\TubeGrab.exe
echo   Single file: dist\single\TubeGrab.exe
echo.
pause
exit /b 0

:failed
echo.
echo  Build failed. Scroll up for details.
echo.
pause
exit /b 1
