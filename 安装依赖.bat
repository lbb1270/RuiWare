@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel% equ 0 (
  set "RUIWARE_PYTHON=py -3.12"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo 未找到 Python。请先阅读《安装与运行说明.md》并安装 64 位 Python 3.12。
    pause
    exit /b 1
  )
  set "RUIWARE_PYTHON=python"
)

echo 正在安装 RuiWare CAD 运行依赖……
%RUIWARE_PYTHON% -m pip install --upgrade pip
if errorlevel 1 goto :failed
%RUIWARE_PYTHON% -m pip install -r requirements.txt
if errorlevel 1 goto :failed

echo.
echo 安装完成。现在可以双击“启动RuiWare.bat”。
pause
exit /b 0

:failed
echo.
echo 安装失败，请检查网络连接和 Python 版本，再按《安装与运行说明.md》排查。
pause
exit /b 1
