from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _csv_env(name: str, default: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in os.getenv(name, default).split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    project_root: Path = PROJECT_ROOT
    resources_dir: Path = PROJECT_ROOT / "resources"
    frontend_dir: Path = PROJECT_ROOT / "frontend"
    database_path: Path = PROJECT_ROOT / "resources" / "ai_chef.db"

    dashscope_api_key: str | None = os.getenv("DASHSCOPE_API_KEY")
    dashscope_base_url: str | None = os.getenv("DASHSCOPE_BASE_URL")
    dashscope_model: str = os.getenv("DASHSCOPE_MODEL", "qwen3.5-plus")
    tavily_api_key: str | None = os.getenv("TAVILY_API_KEY")

    aliyun_oss_access_key_id: str | None = os.getenv("ALIYUN_OSS_ACCESS_KEY_ID")
    aliyun_oss_access_key_secret: str | None = os.getenv("ALIYUN_OSS_ACCESS_KEY_SECRET")
    aliyun_oss_endpoint: str | None = os.getenv("ALIYUN_OSS_ENDPOINT")
    aliyun_oss_bucket: str = os.getenv("ALIYUN_OSS_BUCKET", "shifanshen-ai-chef")
    aliyun_oss_upload_expires: int = int(os.getenv("ALIYUN_OSS_UPLOAD_EXPIRES", "600"))
    aliyun_oss_download_expires: int = int(os.getenv("ALIYUN_OSS_DOWNLOAD_EXPIRES", "600"))

    cors_origins: tuple[str, ...] = _csv_env(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000",
    )
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))


def get_settings() -> Settings:
    database_value = os.getenv("AI_CHEF_DB_PATH")
    database_path = Path(database_value).expanduser() if database_value else PROJECT_ROOT / "resources" / "ai_chef.db"
    if not database_path.is_absolute():
        database_path = (PROJECT_ROOT / database_path).resolve()

    resources_dir = database_path.parent
    resources_dir.mkdir(parents=True, exist_ok=True)

    return Settings(resources_dir=resources_dir, database_path=database_path)


settings = get_settings()
