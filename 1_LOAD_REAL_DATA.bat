@echo off
rem ขั้น 1: โหลดข้อมูลจริง (รวมต้นทุน) เข้า MySQL ฐาน product_health_real
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PH_DB_NAME=product_health_real
set PH_WITH_COST=1
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul || set "PY=%USERPROFILE%\anaconda3\python.exe"
echo Installing libraries (first time only)...
"%PY%" -m pip install -q -r requirements.txt
echo.
echo Loading REAL data into database: product_health_real
echo Type your MySQL root password, then press Enter. Nothing shows while typing - this is normal.
"%PY%" tools\load_real_data.py
echo.
pause
