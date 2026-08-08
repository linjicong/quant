@echo off
chcp 936 >nul
setlocal enabledelayedexpansion

REM Quart API 启动脚本(Windows)
REM 用法:
REM   start_api.bat            启动,默认端口 8000
REM   start_api.bat 9000       指定端口
REM   start_api.bat stop       停止

cd /d "%~dp0"

set "APP=api.py"
set "LOG_DIR=logs"
set "LOG_FILE=%LOG_DIR%\api.log"
set "ERR_FILE=%LOG_DIR%\api.err"
set "PID_FILE=%LOG_DIR%\api.pid"

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

REM ---------- stop 子命令 ----------
if /i "%~1"=="stop" goto :stop

set "PORT=%~1"
if "%PORT%"=="" set "PORT=8000"

REM 1. 检查应用入口
if not exist "%APP%" (
  echo [错误] 未找到 %APP%,请先创建 Quart 应用入口。
  echo        api.py 需接受 --port 参数,例如:
  echo            if __name__ == "__main__":
  echo                import argparse; p=argparse.ArgumentParser^(^); p.add_argument^("--port",type=int,default=8000^)
  echo                a=p.parse_args^(^); app.run^(host="0.0.0.0", port=a.port^)
  exit /b 1
)

REM 2. 激活 venv(优先 .venv,其次 venv)
if exist ".venv\Scripts\activate.bat" (
  call ".venv\Scripts\activate.bat"
  echo [OK] 已激活虚拟环境: .venv
) else if exist "venv\Scripts\activate.bat" (
  call "venv\Scripts\activate.bat"
  echo [OK] 已激活虚拟环境: venv
) else (
  echo [提示] 未发现 venv,使用系统 python
)

REM 3. 检查 quart 是否安装
python -c "import quart" 2>nul
if errorlevel 1 (
  echo [错误] 未安装 quart,请执行: pip install quart
  exit /b 1
)

REM 4. 停止旧实例
if exist "%PID_FILE%" (
  for /f "tokens=*" %%i in (%PID_FILE%) do taskkill /PID %%i /F >nul 2>&1
  del "%PID_FILE%" 2>nul
)

REM 5. 后台启动(用 PowerShell 拿到 PID,便于停止)
if exist "%LOG_FILE%" del "%LOG_FILE%"
if exist "%ERR_FILE%" del "%ERR_FILE%"
echo [启动] Quart API  port=%PORT%  log=%LOG_FILE%

set "APP_PID="
for /f "tokens=*" %%i in ('powershell -NoProfile -Command "(Start-Process -FilePath 'python' -ArgumentList '\"%APP%\" --port %PORT%' -WindowStyle Hidden -PassThru -RedirectStandardOutput '%LOG_FILE%' -RedirectStandardError '%ERR_FILE%').Id"') do set "APP_PID=%%i"

if "%APP_PID%"=="" (
  echo [错误] 启动失败,请检查 python 是否在 PATH 中
  exit /b 1
)

> "%PID_FILE%" echo %APP_PID%
echo [OK] PID=%APP_PID%
echo 日志: type "%LOG_FILE%"
echo 停止: "%~nx0" stop
goto :eof

:stop
if exist "%PID_FILE%" (
  set "PID="
  for /f "tokens=*" %%i in (%PID_FILE%) do set "PID=%%i"
  if defined PID (
    taskkill /PID !PID! /F >nul 2>&1
    echo [停止] PID=!PID!
  )
  del "%PID_FILE%" 2>nul
) else (
  echo [提示] 无运行中的实例
)
goto :eof
