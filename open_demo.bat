@echo off
rem Double-click: open the demo notebook in Jupyter
cd /d "%~dp0"
set "JUP=jupyter"
where jupyter >nul 2>nul || set "JUP=%USERPROFILE%\anaconda3\Scripts\jupyter.exe"
"%JUP%" notebook 15-6_Bling_demo.ipynb
