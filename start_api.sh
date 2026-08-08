#!/usr/bin/env bash
# Quart API 启动脚本(Git Bash / WSL / Linux / macOS)
#
# 用法:
#   ./start_api.sh            # 启动,默认端口 8000
#   ./start_api.sh 9000       # 指定端口
#   ./start_api.sh stop       # 停止
#
# 行为:激活 venv(若存在)-> 检查 quart -> 后台运行 api.py -> 日志写入 logs/api.log
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

APP="api.py"
LOG_DIR="logs"
LOG_FILE="$LOG_DIR/api.log"
PID_FILE="$LOG_DIR/api.pid"
VENV_DIRS=(".venv" "venv" "env")

mkdir -p "$LOG_DIR"

# 激活第一个找到的 venv(Windows venv 在 Scripts/,类 Unix 在 bin/)
activate_venv() {
  for d in "${VENV_DIRS[@]}"; do
    if [[ -f "$d/Scripts/activate" ]]; then
      # shellcheck disable=SC1091
      source "$d/Scripts/activate"; return 0
    elif [[ -f "$d/bin/activate" ]]; then
      # shellcheck disable=SC1091
      source "$d/bin/activate"; return 0
    fi
  done
  return 1
}

# ---------- stop 子命令 ----------
if [[ "${1:-}" == "stop" ]]; then
  if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    PID="$(cat "$PID_FILE")"
    kill "$PID" 2>/dev/null || true
    echo "⏹ 已停止 PID=$PID"
    rm -f "$PID_FILE"
  else
    echo "ℹ 无运行中的实例"
  fi
  exit 0
fi

PORT="${1:-8000}"

# 1. 检查应用入口
if [[ ! -f "$APP" ]]; then
  echo "❌ 未找到 $APP,请先创建 Quart 应用入口。" >&2
  echo "   提示: api.py 需接受 --port 参数,例如:" >&2
  echo '     if __name__ == "__main__":' >&2
  echo '         import argparse; p=argparse.ArgumentParser(); p.add_argument("--port",type=int,default=8000)' >&2
  echo '         a=p.parse_args(); app.run(host="0.0.0.0", port=a.port)' >&2
  exit 1
fi

# 2. 激活 venv
if activate_venv; then
  echo "✅ 已激活虚拟环境"
else
  echo "ℹ 未发现 venv,使用系统 python"
fi

# 3. 检查 quart 是否安装
if ! python -c "import quart" 2>/dev/null; then
  echo "❌ 未安装 quart,请执行: python -m pip install quart" >&2
  exit 1
fi

# 4. 停止旧实例(若仍在运行)
if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  kill "$(cat "$PID_FILE")" 2>/dev/null || true
  sleep 1
fi
rm -f "$PID_FILE"

# 5. 后台启动
echo "🚀 启动 Quart API  port=$PORT  log=$LOG_FILE"
nohup python "$APP" --port "$PORT" >> "$LOG_FILE" 2>&1 &
APP_PID=$!
echo "$APP_PID" > "$PID_FILE"

echo "✅ 已启动 PID=$APP_PID"
echo "   日志: tail -f $LOG_FILE"
echo "   停止: ./start_api.sh stop"
