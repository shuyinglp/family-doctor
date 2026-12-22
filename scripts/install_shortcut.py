"""创建桌面快捷方式（Windows）——双击即用桌面版（内置浏览器窗口）。

用法： python scripts/install_shortcut.py
会在桌面创建「智能家庭健康管理.lnk」，双击后：
  - 用 pythonw 启动 desktop.py（不弹黑框）
  - 打开原生应用窗口（WebView2 内核，不依赖外部浏览器）

也可以在打包好的发布目录里直接运行 `创建桌面图标.bat` 完成同样的事。
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _shared_venv_dir() -> Path:
    """与版本无关的固定环境目录：%LOCALAPPDATA%\\family-doctor\\venv（Windows）。"""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "family-doctor" / "venv"


def _find_pythonw() -> Path | None:
    """定位桌面版要用的 python（用 python.exe + --hide-console，不用 pythonw）。

    优先级：固定共享目录的 venv → 本目录 .venv（旧版本布局）→ 当前解释器。
    """
    for cand in (
        _shared_venv_dir() / "Scripts" / "python.exe",
        _shared_venv_dir() / "Scripts" / "pythonw.exe",
        ROOT / ".venv" / "Scripts" / "python.exe",
        ROOT / ".venv" / "Scripts" / "pythonw.exe",
    ):
        if cand.exists():
            return cand
    exe = Path(sys.executable)
    if exe.exists():
        return exe
    return None


def _desktop_dir() -> Path | None:
    candidates = [
        Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop",
        Path(os.environ.get("OneDrive", "")) / "Desktop",
    ]
    for d in candidates:
        if str(d) and d.exists():
            return d
    return None


def main() -> int:
    if sys.platform != "win32":
        print("此脚本仅用于 Windows 创建桌面快捷方式。")
        return 1

    python_exe = _find_pythonw()
    if python_exe is None:
        print("未找到 Python 可执行文件。")
        return 1

    desktop = _desktop_dir()
    if desktop is None:
        print("未找到桌面目录。")
        return 1

    icon = ROOT / "favicon.ico"
    if not icon.exists():
        icon = ROOT / "frontend" / "dist" / "favicon.ico"
    if not icon.exists():
        icon = python_exe

    link = desktop / "智能家庭健康管理.lnk"
    desktop_py = ROOT / "desktop.py"

    ps_body = f"""$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut("{link}")
$sc.TargetPath = "{python_exe}"
$sc.Arguments = '"{desktop_py}" --hide-console'
$sc.WorkingDirectory = "{ROOT}"
$sc.Description = "智能家庭健康管理 · 桌面版"
$sc.IconLocation = "{icon},0"
$sc.Save()
"""
    # 用临时 .ps1 文件避免命令行引号转义问题
    tmp = Path(tempfile.gettempdir()) / "fd_make_shortcut.ps1"
    tmp.write_text(ps_body, encoding="utf-8-sig")
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tmp)],
            capture_output=True, text=True,
        )
        if r.returncode != 0:
            print("创建失败：", (r.stderr or r.stdout).strip())
            return 1
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass

    print("已创建桌面快捷方式：", link)
    print("双击即可打开「智能家庭健康管理」桌面应用。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
