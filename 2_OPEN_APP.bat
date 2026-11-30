@echo off
rem ขั้น 2: เปิดแอปกับข้อมูลจริง (หน้าต่างสีดำนี้ห้ามปิดระหว่างใช้งาน)
cd /d "%~dp0"
set "JUP=jupyter"
where jupyter >nul 2>nul || set "JUP=%USERPROFILE%\anaconda3\Scripts\jupyter.exe"
"%JUP%" notebook Bling_app_REAL_private.ipynb
