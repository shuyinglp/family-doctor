@echo off
chcp 65001 >nul
title 智能家庭健康管理 - 桌面版
cd /d "%~dp0"

echo.
echo  ============================================
echo    智能家庭健康管理 Agent  v0.2.2  · 桌面版 
echo  ============================================
echo.

set "ROOT=%~dp0"
rem Fixed env dir shared across versions: %LOCALAPPDATA%\family-doctor\venv
set "APPDIR=%LOCALAPPDATA%\family-doctor"
if not defined LOCALAPPDATA set "APPDIR=%USERPROFILE%\AppData\Local\family-doctor"
set "VENV=%APPDIR%\venv"
set "PY=%VENV%\Scripts\python.exe"
set "LAUNCHER="

rem Legacy (older versions): a .venv next to this bat - reuse it if the shared one does not exist
if exist "%PY%" goto :run
if exist "%ROOT%.venv\Scripts\python.exe" (
  set "VENV=%ROOT%.venv"
  set "PY=%VENV%\Scripts\python.exe"
  goto :run
)

echo [1/2] First use: preparing the Python environment and installing dependencies...
echo This needs internet access (about 2-5 minutes).
echo.

rem Detect a real, WORKING Python (skip Windows Store alias stubs and broken installs missing python311.dll)
set "LAUNCHER="
set "PYPROBE=%TEMP%\fd-pyprobe.txt"
py -3 -c "import sys; print(sys.version)" >"%PYPROBE%" 2>nul
findstr /r /c:"[0-9]\.[0-9]" "%PYPROBE%" >nul 2>nul
if not errorlevel 1 set "LAUNCHER=py -3"
del /q "%PYPROBE%" >nul 2>nul
if defined LAUNCHER goto :have_python
python -c "import sys; print(sys.version)" >"%PYPROBE%" 2>nul
findstr /r /c:"[0-9]\.[0-9]" "%PYPROBE%" >nul 2>nul
if not errorlevel 1 set "LAUNCHER=python"
del /q "%PYPROBE%" >nul 2>nul
if defined LAUNCHER goto :have_python
:have_python

if not defined LAUNCHER goto :no_python
goto :make_venv

:no_python
rem No Python found: try auto download and silent install
call "%~dp0install_python.bat"
if errorlevel 1 goto :no_python_manual
if defined PY_EXE set "LAUNCHER=%PY_EXE%"
goto :make_venv

:make_venv
%LAUNCHER% -m venv "%VENV%"
if not exist "%PY%" goto :venv_fail

"%PY%" -m pip install --upgrade pip >nul 2>nul
"%PY%" -m pip install -r "%ROOT%requirements.txt" -r "%ROOT%requirements-p1.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple --timeout 60
if errorlevel 1 goto :pip_retry_default
goto :run

:pip_retry_default
echo.
echo 国内镜像安装失败，尝试默认源重试...
"%PY%" -m pip install -r "%ROOT%requirements.txt" -r "%ROOT%requirements-p1.txt" --timeout 60
if errorlevel 1 goto :pip_fail

:run
if not exist "%ROOT%.env" copy "%ROOT%.env.example" "%ROOT%.env" >nul 2>nul
echo [2/2] 正在打开桌面应用...
start "" /D "%~dp0" "%PY%" "%~dp0desktop.py" --hide-console
exit /b 0

:venv_fail
if defined FD_AUTOINSTALLED goto :venv_fail_real
set "FD_AUTOINSTALLED=1"
echo.
echo [提示] 本机 Python 运行环境异常（可能缺少 python311.dll 等组件），正在自动下载安装一个可用的 Python...
call "%~dp0install_python.bat"
if errorlevel 1 goto :venv_fail_real
if defined PY_EXE set "LAUNCHER=%PY_EXE%"
goto :make_venv

:venv_fail_real
echo.
echo [错误] 已找到 Python，但创建运行环境失败.
echo 请关闭后重试；若仍失败，请重新安装 Python 3.11+ 并勾选 Add Python to PATH.
echo.
pause
exit /b 1

:no_python_manual
echo.
echo [错误] 未检测到 Python 3.11+，自动安装也未成功.
echo 请手动安装 Python，再重新双击本脚本:
echo https://www.python.org/downloads/
echo 安装时请勾选 "Add Python to PATH".
echo.
pause
exit /b 1

:pip_fail
echo.
echo [错误] 依赖安装失败，请检查网络后重新运行. 
echo.
pause
exit /b 1
