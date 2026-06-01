@echo off
chcp 65001 >nul
echo.
echo ================================================
echo   DDSP-SVC AI Cover Tool - Easy Launch
echo ================================================
echo.
cd /d "%~dp0"

if not exist "env\python.exe" (
    echo ERROR: Python env not found!
    echo.
    pause
    exit
)

echo Starting GUI...
echo.
echo ================================================
echo.
"env\python.exe" "gui_inference.py"

