@echo off
REM Double-click to open the Bling dev app (Bling_app_DEV.ipynb) in Jupyter
cd /d "%~dp0"
set "JUP="
where jupyter >nul 2>nul && set "JUP=jupyter"
if not defined JUP if exist "%USERPROFILE%\anaconda3\Scripts\jupyter.exe" set "JUP=%USERPROFILE%\anaconda3\Scripts\jupyter.exe"
if not defined JUP if exist "%LOCALAPPDATA%\anaconda3\Scripts\jupyter.exe" set "JUP=%LOCALAPPDATA%\anaconda3\Scripts\jupyter.exe"
if not defined JUP if exist "%ProgramData%\anaconda3\Scripts\jupyter.exe" set "JUP=%ProgramData%\anaconda3\Scripts\jupyter.exe"
if not defined JUP (
  echo Jupyter not found. Please install Anaconda first: https://www.anaconda.com/download
  pause
  exit /b 1
)
echo Opening Bling_app_DEV.ipynb ... keep this window open while you use the app.
"%JUP%" notebook Bling_app_DEV.ipynb
