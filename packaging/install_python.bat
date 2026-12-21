@echo off
chcp 65001 >nul
rem Auto download and silently install Python 3.11.9 (Windows x64).
rem Called by the launcher bat when Python is not found.
rem On success: exit 0 and set PY_EXE to a usable python command.
rem On failure: exit non-zero.

setlocal EnableDelayedExpansion

set "PYVER=3.11.9"
set "PYINST=%TEMP%\fd-python-%PYVER%-amd64.exe"
set "URL_TUNA=https://mirrors.tuna.tsinghua.edu.cn/python/%PYVER%/python-%PYVER%-amd64.exe"
set "URL_OFFICIAL=https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-amd64.exe"

echo.
echo [自动安装] 这台电脑还没有 Python，正在下载 Python %PYVER%（约 26 MB）...
echo.

set "DOWNLOADED="
where curl >nul 2>nul
if errorlevel 1 goto :use_ps

curl -L --fail --connect-timeout 20 -o "%PYINST%" "%URL_TUNA%" >nul 2>nul
if exist "%PYINST%" set "DOWNLOADED=1"
if not defined DOWNLOADED (
  curl -L --fail --connect-timeout 20 -o "%PYINST%" "%URL_OFFICIAL%" >nul 2>nul
  if exist "%PYINST%" set "DOWNLOADED=1"
)
goto :after_download

:use_ps
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri '%URL_TUNA%' -OutFile '%PYINST%' -UseBasicParsing -TimeoutSec 180 } catch { exit 1 }" >nul 2>nul
if not exist "%PYINST%" (
  powershell -NoProfile -Command "try { Invoke-WebRequest -Uri '%URL_OFFICIAL%' -OutFile '%PYINST%' -UseBasicParsing -TimeoutSec 180 } catch { exit 1 }" >nul 2>nul
)
if exist "%PYINST%" set "DOWNLOADED=1"

:after_download
if not defined DOWNLOADED goto :download_fail
if not exist "%PYINST%" goto :download_fail
for %%F in ("%PYINST%") do set "PYSIZE=%%~zF"
if "%PYSIZE%"=="" goto :download_fail
if %PYSIZE% LSS 1000000 goto :download_fail

echo [自动安装] 下载完成，正在静默安装（约 1-2 分钟；如弹出权限提示请点“是”）...
"%PYINST%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_launcher=1 Include_pip=1
del /q "%PYINST%" >nul 2>nul

rem Locate the installed python
set "FOUND="
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "FOUND=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined FOUND if exist "%ProgramFiles%\Python311\python.exe" set "FOUND=%ProgramFiles%\Python311\python.exe"
if not defined FOUND if exist "%ProgramFiles(x86)%\Python311\python.exe" set "FOUND=%ProgramFiles(x86)%\Python311\python.exe"
if not defined FOUND (
  py -3 -c "import sys" >nul 2>nul
  if not errorlevel 1 set "FOUND=py -3"
)
if not defined FOUND (
  python -c "import sys" >nul 2>nul
  if not errorlevel 1 set "FOUND=python"
)
if not defined FOUND goto :install_fail

echo [自动安装] Python 已安装：!FOUND!
endlocal & set "PY_EXE=%FOUND%"
exit /b 0

:download_fail
echo [自动安装] 下载失败。请检查网络后重试，或手动安装：https://www.python.org/downloads/
endlocal & exit /b 1

:install_fail
echo [自动安装] 安装未成功。请手动安装：https://www.python.org/downloads/
echo 安装时请勾选 "Add Python to PATH", 装好后重新双击启动脚本. 
endlocal & exit /b 1
