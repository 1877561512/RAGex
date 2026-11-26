@echo off
chcp 65001 >nul
cd /d %~dp0

echo ========================================
echo  强制结束旧的后端进程
echo ========================================
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*uvicorn*' -or $_.CommandLine -like '*start.bat*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 2 /nobreak >nul

echo ========================================
echo  启动新服务
echo ========================================
call start.bat
