@echo off
chcp 65001 >nul
cd /d %~dp0
echo ========================================
echo  1/3 下载 Python 依赖包到 offline_wheels/
echo ========================================
mkdir offline_wheels
pip download -r backend\requirements.txt -d offline_wheels
if errorlevel 1 goto :error

echo ========================================
echo  2/3 下载 Embedding 模型到 models/
echo ========================================
python backend\prefetch_model.py
if errorlevel 1 goto :error

echo ========================================
echo  3/3 构建前端到 frontend/dist/
echo ========================================
cd frontend
call npm install
call npm run build
cd ..

echo ========================================
echo  完成。把整个 RAGex 目录拷贝到内网电脑。
echo ========================================
goto :eof

:error
echo 准备失败，请检查网络或错误信息。
pause
