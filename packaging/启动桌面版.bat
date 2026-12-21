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
set "VENV=%ROOT%.venv"
set "PYW=%VENV%\Scripts\python.exe"
set "PY=%VENV%\Scripts\python.exe"

if exist "%PY%" goto :run

echo [1/2] 首次使用：正在准备 Python 环境并安装依赖...
echo 需要联网，约 2-5 分钟，请耐心等待...
echo.

rem 探测可用的 Python（排除 Windows 商店占位符：py/python 别名会报 Python was not found）
set "LAUNCHER="
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "LAUNCHER=py -3"
if defined LAUNCHER goto :have_python
python -c "import sys" >nul 2>nul
if not errorlevel 1 set "LAUNCHER=python"
:have_python
if not defined LAUNCHER goto :no_python

%LAUNCHER% -m venv "%VENV%"
if not exist "%PY%" goto :no_python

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
start "" /D "%~dp0" "%~dp0.venv\Scripts\python.exe" "%~dp0desktop.py" --hide-console
exit /b 0

:no_python
echo.
echo [错误] 未检测到 Python 3.11+（这台电脑还没有安装 Python）. 
echo 请先安装 Python，再重新双击本脚本: 
echo https://www.python.org/downloads/
start "" "https://www.python.org/downloads/"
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
