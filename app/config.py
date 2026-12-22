import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


def default_data_dir() -> Path:
    """数据目录：优先取环境变量 FAMILY_DOCTOR_DATA_DIR（安装包用固定目录，跨版本不丢数据），
    否则用项目内 data/（开发/本地运行不变）。"""
    env = os.environ.get("FAMILY_DOCTOR_DATA_DIR", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return BASE_DIR / "data"


DATA_DIR = default_data_dir()
UPLOAD_DIR = DATA_DIR / "uploads"
# v5.1：会话附件留档（聊天里发来的图片/PDF，可在会话里回看、再导入）
CHAT_ATTACH_DIR = DATA_DIR / "chat_attachments"
DB_PATH = DATA_DIR / "db.sqlite3"
DATABASE_URL = f"sqlite:///{DB_PATH}"


class Settings(BaseSettings):
    app_name: str = "智能家庭健康管理 Agent"
    app_version: str = "0.2.5"
    host: str = "127.0.0.1"
    port: int = 8000
    deepseek_api_key: str = ""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
