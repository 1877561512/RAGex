@echo off
chcp 65001 >nul
cd /d %~dp0
echo ========================================
echo  从本地离线包安装 Python 依赖
echo ========================================
python -m pip install --no-index --find-links=offline_wheels -r backend\requirements.txt
if errorlevel 1 goto :error
echo 安装完成。进入 backend 目录双击 start.bat 启动。
goto :eof

:error
echo 安装失败，请检查 Python 版本（需 3.10+）与离线包完整性。
pause
