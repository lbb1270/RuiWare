@echo off
setlocal
chcp 65001 >nul

for /f "tokens=5" %%p in ('netstat -ano ^| findstr "127.0.0.1:4188" ^| findstr "LISTENING"') do (
  taskkill /PID %%p /F >nul 2>nul
)

echo RuiWare 服务已停止。
pause
