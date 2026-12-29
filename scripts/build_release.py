"""生成发布安装包（GitHub Releases 的资产）。

用法： python scripts/build_release.py
输出： dist-package/family-doctor-v<版本>.zip

包里只放「运行所需 + 一键启动脚本」：
  - app/  migrations/  alembic.ini  requirements*.txt  .env.example  README.md
  - frontend/dist（前端构建产物）
  - desktop.py（桌面版入口）
  - favicon.ico / scripts/install_shortcut.py
  - 启动.bat / 启动桌面版.bat / 创建桌面图标.bat / install_python.bat / start.command / 使用说明.txt
  - 空的 data/uploads、data/chat_attachments（数据目录，不含任何隐私数据）

不含：.venv、.git、docs、tests、prototype、data 里的任何用户数据、密钥。
"""

from __future__ import annotations

import os
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402


def _read_version() -> str:
    return settings.app_version


def _copy_code(pkg: Path) -> None:
    for name in ("app", "migrations"):
        dst = pkg / name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(
            ROOT / name, dst,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for name in ("alembic.ini", "requirements.txt", "requirements-p1.txt", ".env.example", "README.md", "desktop.py"):
        shutil.copy2(ROOT / name, pkg / name)


def _copy_frontend(pkg: Path) -> None:
    dist = ROOT / "frontend" / "dist"
    if not dist.is_dir():
        raise SystemExit("缺少 frontend/dist，请先在 frontend 目录执行 npm run build")
    dst = pkg / "frontend" / "dist"
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(dist / "index.html", dst / "index.html")
    shutil.copytree(dist / "assets", dst / "assets")
    for f in dist.iterdir():
        if f.is_file() and f.name in ("favicon.ico", "favicon.svg"):
            shutil.copy2(f, dst / f.name)


def _copy_assets(pkg: Path) -> None:
    icon = ROOT / "frontend" / "dist" / "favicon.ico"
    if icon.exists():
        shutil.copy2(icon, pkg / "favicon.ico")
        (pkg / "frontend" / "dist").mkdir(parents=True, exist_ok=True)
        shutil.copy2(icon, pkg / "frontend" / "dist" / "favicon.ico")
    scripts = pkg / "scripts"
    scripts.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "scripts" / "install_shortcut.py", scripts / "install_shortcut.py")


def _ensure_wrappers(pkg: Path, version: str, saved: dict[str, bytes]) -> None:
    """确保一键启动脚本存在：优先取仓库 packaging/（版本可追溯），再取发布目录里的旧文件。

    统一把脚本里写死的「vX.Y.Z」替换为当前版本号（版本号单一事实源 = app/config.py），
    避免改版本时漏改 bat / command / txt 导致启动界面显示旧版本。
    """
    import re
    ver_tag = f"v{version}"
    for name in ("启动.bat", "启动桌面版.bat", "创建桌面图标.bat", "install_python.bat", "start.command", "使用说明.txt"):
        cand = ROOT / "packaging" / name
        if cand.exists():
            data = cand.read_bytes()
        elif name in saved:
            data = saved[name]
        else:
            raise SystemExit(f"缺少启动脚本 {name}：请在 packaging/ 下准备（或发布目录 dist-package/family-doctor-v{version}）")
        text = data.decode("utf-8", errors="ignore")
        text = re.sub(r"v\d+\.\d+\.\d+", ver_tag, text)
        (pkg / name).write_text(text, encoding="utf-8")


def _make_data_dirs(pkg: Path) -> None:
    (pkg / "data" / "uploads").mkdir(parents=True, exist_ok=True)
    (pkg / "data" / "chat_attachments").mkdir(parents=True, exist_ok=True)


def main() -> int:
    version = _read_version()
    pkg = ROOT / "dist-package" / f"family-doctor-v{version}"

    # 先把发布目录里已有的启动脚本读进内存，再重建目录（避免把自己删掉）
    names = ("启动.bat", "启动桌面版.bat", "创建桌面图标.bat", "install_python.bat", "start.command", "使用说明.txt")
    saved: dict[str, bytes] = {}
    for n in names:
        cand = pkg / n
        if cand.exists():
            saved[n] = cand.read_bytes()

    if pkg.exists():
        shutil.rmtree(pkg)
    pkg.mkdir(parents=True)

    _copy_code(pkg)
    _copy_frontend(pkg)
    _copy_assets(pkg)
    _ensure_wrappers(pkg, version, saved)
    _make_data_dirs(pkg)

    out = ROOT / "dist-package" / f"family-doctor-v{version}.zip"
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(pkg):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".venv", ".git")]
            for f in files:
                if f.endswith(".pyc"):
                    continue
                full = Path(root) / f
                z.write(full, os.path.relpath(full, pkg.parent))

    print(f"release zip: {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
