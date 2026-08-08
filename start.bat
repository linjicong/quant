@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   A股数据终端 启动中...
echo   浏览器访问: http://localhost:8501
echo   按 Ctrl+C 停止
echo ========================================
echo [启动检查] 检查A股数据是否最新...
python check_and_update.py
echo.
python -m streamlit run "🏠首页.py" --server.port 8501
pause
