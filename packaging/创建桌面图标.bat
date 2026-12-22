@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "APPDIR=%LOCALAPPDATA%\family-doctor"
if not defined LOCALAPPDATA set "APPDIR=%USERPROFILE%\AppData\Local\family-doctor"
set "PY=%APPDIR%\venv\Scripts\python.exe"
if not exist "%PY%" if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo  还没准备好运行环境——请先双击「启动桌面版.bat」一次, 
  echo  然后回来再运行本脚本创建桌面图标. 
  pause
  exit /b 1
)
"%PY%" "%~dp0scripts\install_shortcut.py"
echo.
pause
