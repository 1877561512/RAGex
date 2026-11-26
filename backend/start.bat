@echo off
chcp 65001 >nul
cd /d %~dp0

if not exist .env copy ..\.env.example .env >nul
if not exist data mkdir data

set HF_HOME=%CD%\..\models
set HF_HUB_OFFLINE=1

rem 优先使用项目内虚拟环境；拷贝到别的电脑后路径失效则回退到全局 python
set PYTHON_CMD=python
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import fastapi" >nul 2>&1
  if not errorlevel 1 set PYTHON_CMD=.venv\Scripts\python.exe
)

echo ========================================
echo  初始化数据库（使用 %PYTHON_CMD%）
echo ========================================
%PYTHON_CMD% -m app.init_db
if errorlevel 1 goto :error

echo ========================================
echo  启动服务，浏览器访问 http://localhost:8000
echo  按 Ctrl+C 停止
echo ========================================
%PYTHON_CMD% -m uvicorn app.main:app --host 0.0.0.0 --port 8000
goto :eof

:error
echo 启动失败，请检查上面的错误信息。
echo 如果提示缺少模块，请先运行项目根目录的 内网安装.bat 安装依赖。
pause
