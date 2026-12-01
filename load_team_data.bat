@echo off
rem For teammates: load the masked data in data\team_demo into your own MySQL, then calculate
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul || set "PY=%USERPROFILE%\anaconda3\python.exe"
echo Installing libraries (first time only)...
"%PY%" -m pip install -q -r requirements.txt
if errorlevel 1 (
    echo Could not install required Python libraries.
    pause
    exit /b 1
)
echo Type your MySQL root password then Enter. Nothing shows while typing - this is normal.
"%PY%" tools\load_team_data.py
echo.
pause
