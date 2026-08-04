@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "RUIWARE_URL=http://127.0.0.1:4188/"

powershell -NoProfile -Command "try { $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri '%RUIWARE_URL%'; exit 0 } catch { exit 1 }"
if %errorlevel% equ 0 (
  start "" "%RUIWARE_URL%"
  exit /b 0
)

where py >nul 2>nul
if %errorlevel% equ 0 (
  set "RUIWARE_PYTHON=py -3.12"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo 未找到 Python。请先运行“安装依赖.bat”并阅读《安装与运行说明.md》。
    pause
    exit /b 1
  )
  set "RUIWARE_PYTHON=python"
)

%RUIWARE_PYTHON% -c "import OCP, jsonschema" >nul 2>nul
if errorlevel 1 (
  echo RuiWare CAD 依赖未安装。请先双击“安装依赖.bat”。
  pause
  exit /b 1
)

echo 正在启动 RuiWare……
start "RuiWare Server" /min cmd /c "%RUIWARE_PYTHON% server.py 1>>ruiware-server.out.log 2>>ruiware-server.err.log"

for /l %%i in (1,1,20) do (
  powershell -NoProfile -Command "try { $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 -Uri '%RUIWARE_URL%'; exit 0 } catch { exit 1 }"
  if not errorlevel 1 (
    start "" "%RUIWARE_URL%"
    exit /b 0
  )
  powershell -NoProfile -Command "Start-Sleep -Milliseconds 500"
)

echo RuiWare 启动超时，请查看 ruiware-server.err.log。
pause
exit /b 1
