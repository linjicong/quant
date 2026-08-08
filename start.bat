@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   A股数据终端 启动中...
echo   浏览器访问: http://localhost:8501
echo   按 Ctrl+C 停止
echo ========================================
python -m streamlit run "🏠首页.py" --server.port 8501
pause
