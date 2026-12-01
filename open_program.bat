@echo off
rem ดับเบิลคลิกไฟล์นี้ เพื่อเปิดโปรแกรมระบบวิเคราะห์สุขภาพสินค้า
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul || set "PY=%USERPROFILE%\anaconda3\python.exe"
"%PY%" main.py
pause
