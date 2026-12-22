#!/bin/bash
# 智能家庭健康管理 Agent · 一键启动（macOS / Linux）
# 双击 .command 或终端执行： bash start.command
cd "$(dirname "$0")" || exit 1

echo
echo "  ============================================"
echo "    智能家庭健康管理 Agent  v0.2.2"
echo "  ============================================"
echo

# 与版本无关的固定环境目录（升级不重装依赖）
SHARED="$HOME/.local/share/family-doctor/venv"
if [ -x "$SHARED/bin/python" ]; then
  VENV="$SHARED"
else
  VENV=".venv"
fi
PY="$VENV/bin/python"

if [ ! -x "$PY" ]; then
  echo "  [1/3] 未检测到 Python 环境，正在创建虚拟环境并安装依赖..."
  echo "        首次启动可能需要 2-5 分钟，请耐心等待..."
  # 固定环境目录（跨版本复用）
  mkdir -p "$(dirname "$SHARED")"
  VENV="$SHARED"
  PY="$VENV/bin/python"
  if command -v python3.11 >/dev/null 2>&1; then
    python3.11 -m venv "$VENV"
  else
    python3 -m venv "$VENV"
  fi
  if [ ! -x "$PY" ]; then
    echo "  [错误] 未找到 Python 3.11+，请先安装：https://www.python.org/downloads/"
    exit 1
  fi
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install -r requirements.txt -r requirements-p1.txt || { echo "  [错误] 依赖安装失败"; exit 1; }
fi

[ -f ".env" ] || cp .env.example .env 2>/dev/null

echo "  [2/3] 正在启动服务..."
echo
echo "  浏览器打开： http://127.0.0.1:8000"
echo "  （按 Ctrl+C 停止服务）"
echo

( sleep 1.5; (command -v open >/dev/null 2>&1 && open http://127.0.0.1:8000) || (command -v xdg-open >/dev/null 2>&1 && xdg-open http://127.0.0.1:8000) ) &
exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
