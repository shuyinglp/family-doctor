"""智能家庭健康管理 · 桌面应用入口（pywebview）。

双击桌面图标 / `启动桌面版.bat` 时运行：
1. 在后台线程启动内置的 FastAPI 服务（随机可用端口，避免和外部服务冲突）；
2. 用一个原生窗口（WebView2 内核）打开应用——不依赖外部浏览器；
3. 关闭窗口时自动停止服务。

用法：
    python desktop.py            # 启动桌面窗口
    python desktop.py --no-gui   # 只起服务（调试）
"""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _free_port(preferred: int = 8000) -> int:
    """优先用 8000（若空闲），否则让系统分配一个空闲端口。"""
    for port in (preferred,):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serve(port: int) -> None:
    """在后台线程启动 uvicorn。"""
    import uvicorn

    config = uvicorn.Config(
        "app.main:app",
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    server.run()


def _wait_ready(url: str, timeout: float = 30.0) -> bool:
    import urllib.request

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def _hide_console() -> None:
    """Windows：隐藏控制台窗口（改用 python.exe 启动时避免露出黑框）。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="智能家庭健康管理 桌面版")
    parser.add_argument("--port", type=int, default=0, help="指定端口（默认自动）")
    parser.add_argument("--no-gui", action="store_true", help="只启动服务，不打开窗口")
    parser.add_argument("--hide-console", action="store_true", help="启动后隐藏控制台窗口")
    args = parser.parse_args()

    port = args.port or _free_port()
    url = f"http://127.0.0.1:{port}"
    print(f"[family-doctor] 启动服务 {url} ...", flush=True)

    t = threading.Thread(target=_serve, args=(port,), daemon=True)
    t.start()
    if not _wait_ready(url):
        print("[family-doctor] 服务启动超时", file=sys.stderr)
        return 1

    if args.no_gui:
        print("[family-doctor] 服务已就绪（--no-gui），按 Ctrl+C 退出")
        try:
            t.join()
        except KeyboardInterrupt:
            pass
        return 0

    if args.hide_console:
        _hide_console()

    import webview

    webview.create_window(
        "智能家庭健康管理",
        url,
        width=1280,
        height=860,
        min_size=(1024, 700),
        background_color="#f7f4ee",
    )
    try:
        webview.start(gui="edgechromium")
    finally:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
