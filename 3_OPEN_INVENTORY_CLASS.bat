@echo off
rem เปิดแอป Inventory Class (งานส่งอาจารย์ + นำเสนอ) · หน้าต่างสีดำนี้ห้ามปิดระหว่างใช้งาน
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
set "JUP=jupyter"
where jupyter >nul 2>nul || set "JUP=%USERPROFILE%\anaconda3\Scripts\jupyter.exe"
rem เปิดใน Google Chrome ถ้ามี (ถ้าไม่มี ใช้เบราว์เซอร์หลักของเครื่อง)
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "BROWSER="C:/Program Files/Google/Chrome/Application/chrome.exe" %%s"
"%JUP%" notebook 15-6_Bling_InventoryClass.ipynb
