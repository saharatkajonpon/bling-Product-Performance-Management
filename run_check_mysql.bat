@echo off
rem ดับเบิลคลิกไฟล์นี้ เพื่อติดตั้งไลบรารีและทดสอบระบบกับ MySQL ในเครื่องนี้
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul || set "PY=%USERPROFILE%\anaconda3\python.exe"
echo === 1/3 ติดตั้งไลบรารี ===
"%PY%" -m pip install -q -r requirements.txt
echo === 2/3 สร้างข้อมูลทดสอบ (ใช้ทดสอบโค้ดเท่านั้น) ===
"%PY%" tests\make_test_data.py
echo === 3/3 ทดสอบกับ MySQL (ใส่รหัส root เมื่อถาม: ตอนพิมพ์จะไม่มีตัวอักษรขึ้น) ===
"%PY%" tests\check_mysql.py
echo.
pause
