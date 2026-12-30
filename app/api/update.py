from fastapi import APIRouter

from ..services.update_check import check_update

router = APIRouter(prefix="/update", tags=["update"])


@router.get("/status")
def update_status(refresh: bool = False):
    """版本更新检查：对比本地 APP_VERSION 与 GitHub Releases 最新版本。

    - 只做检查 + 提示 + 下载链接，不自动安装（用户手动解压，保留 data/ 与 .venv/）；
    - 结果缓存 6 小时；离线/超时降级为 error 字段，不报错。
    """
    return check_update(force=refresh)
