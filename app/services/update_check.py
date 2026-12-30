"""v0.3.6 版本更新检查：对比本地版本与 GitHub Releases 最新版本。

只做「检查 + 提示 + 下载链接」，不做自动安装/覆盖（用户手动解压，保留 data/ 与 .venv/）。
结果缓存在 DATA_DIR/update.json（6 小时内不重复请求 GitHub）；离线/超时自动降级。
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from ..config import DATA_DIR, settings

GITHUB_REPO = "shuyinglp/family-doctor"
RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases"
CACHE_TTL_HOURS = 6
CACHE_FILE = DATA_DIR / "update.json"


def _ver_tuple(v: str) -> tuple[int, ...]:
    """'v0.3.6' / '0.3.6' → (0, 3, 6)；无法解析返回 ()。"""
    m = re.match(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", (v or "").strip())
    if not m:
        return ()
    return tuple(int(x) if x else 0 for x in m.groups() if x is not None)


def is_newer(latest: str, current: str) -> bool:
    lt, ct = _ver_tuple(latest), _ver_tuple(current)
    if not lt or not ct:
        return False
    # 补齐长度后逐段比较
    n = max(len(lt), len(ct))
    lt += (0,) * (n - len(lt))
    ct += (0,) * (n - len(ct))
    return lt > ct


def _norm_tag(tag: str) -> str:
    t = (tag or "").strip()
    return t if t.startswith("v") else f"v{t}" if t else ""


def _read_cache() -> dict[str, Any] | None:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def _write_cache(data: dict[str, Any]) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _parse_notes(body: str) -> list[str]:
    """把 Release 说明（markdown）压成简短的要点列表（取 `- ` / `### ` 行）。"""
    out: list[str] = []
    for line in (body or "").splitlines():
        t = line.strip()
        if t.startswith("- ") or t.startswith("* "):
            t = t[2:].strip()
        elif t.startswith("### "):
            t = t[4:].strip()
        elif t.startswith("## "):
            t = t[3:].strip()
        else:
            continue
        t = re.sub(r"\*\*", "", t).strip()
        if t and t not in out:
            out.append(t[:120])
        if len(out) >= 8:
            break
    return out


def _fetch_latest() -> dict[str, Any]:
    """请求 GitHub Releases latest；失败抛异常。"""
    with httpx.Client(timeout=8, trust_env=True) as client:
        resp = client.get(RELEASES_API, headers={"Accept": "application/vnd.github+json", "User-Agent": "family-doctor-updater"})
        resp.raise_for_status()
        data = resp.json()
    tag = _norm_tag(data.get("tag_name") or "")
    assets = data.get("assets") or []
    zip_asset = next((a for a in assets if str(a.get("name", "")).endswith(".zip")), None)
    download_url = (zip_asset or {}).get("browser_download_url") or ""
    return {
        "tag": tag,
        "name": (data.get("name") or tag).strip(),
        "html_url": data.get("html_url") or RELEASES_PAGE,
        "published_at": (data.get("published_at") or "")[:10],
        "notes": _parse_notes(data.get("body") or ""),
        "zip_name": (zip_asset or {}).get("name") or "",
        "zip_size": int((zip_asset or {}).get("size") or 0),
        "zip_url": download_url,
    }


def check_update(force: bool = False) -> dict[str, Any]:
    """检查是否有新版本。force=True 忽略缓存重新请求 GitHub。

    返回字段：current / latest / has_update / html_url / zip_url / zip_name / zip_size /
              published_at / notes / checked_at / error
    """
    current = _norm_tag(settings.app_version)
    cached = _read_cache()
    now = datetime.now(timezone.utc)

    use_cache = False
    if cached and not force:
        try:
            checked = datetime.fromisoformat(cached.get("checked_at") or "")
            if checked.tzinfo is None:
                checked = checked.replace(tzinfo=timezone.utc)
            use_cache = (now - checked).total_seconds() < CACHE_TTL_HOURS * 3600
        except Exception:
            use_cache = False

    base: dict[str, Any] = {
        "current": current,
        "latest": "",
        "has_update": False,
        "html_url": RELEASES_PAGE,
        "zip_url": "",
        "zip_name": "",
        "zip_size": 0,
        "published_at": "",
        "notes": [],
        "checked_at": "",
        "error": "",
    }

    if use_cache:
        latest = cached.get("latest") or ""
        return {
            **base,
            "latest": latest,
            "has_update": bool(latest) and is_newer(latest, current),
            "html_url": cached.get("html_url") or RELEASES_PAGE,
            "zip_url": cached.get("zip_url") or "",
            "zip_name": cached.get("zip_name") or "",
            "zip_size": cached.get("zip_size") or 0,
            "published_at": cached.get("published_at") or "",
            "notes": cached.get("notes") or [],
            "checked_at": cached.get("checked_at") or "",
        }

    try:
        latest_data = _fetch_latest()
        latest_data["checked_at"] = now.isoformat(timespec="seconds")
        _write_cache(latest_data)
        latest = latest_data.get("tag") or ""
        return {
            **base,
            "latest": latest,
            "has_update": bool(latest) and is_newer(latest, current),
            "html_url": latest_data.get("html_url") or RELEASES_PAGE,
            "zip_url": latest_data.get("zip_url") or "",
            "zip_name": latest_data.get("zip_name") or "",
            "zip_size": latest_data.get("zip_size") or 0,
            "published_at": latest_data.get("published_at") or "",
            "notes": latest_data.get("notes") or [],
            "checked_at": latest_data.get("checked_at") or "",
        }
    except Exception as exc:  # 离线/超时/限流 → 降级，不报错
        # 有旧缓存就继续用旧的最新版本信息，只标记 error
        if cached and cached.get("latest"):
            latest = cached.get("latest") or ""
            return {
                **base,
                "latest": latest,
                "has_update": bool(latest) and is_newer(latest, current),
                "html_url": cached.get("html_url") or RELEASES_PAGE,
                "zip_url": cached.get("zip_url") or "",
                "zip_name": cached.get("zip_name") or "",
                "zip_size": cached.get("zip_size") or 0,
                "published_at": cached.get("published_at") or "",
                "notes": cached.get("notes") or [],
                "checked_at": cached.get("checked_at") or "",
                "error": f"无法连接 GitHub：{type(exc).__name__}",
            }
        return {**base, "error": f"无法连接 GitHub：{type(exc).__name__}"}
