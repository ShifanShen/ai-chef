from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from uuid import uuid4

import oss2

from backend.config import Settings, settings


ALLOWED_CONTENT_TYPES = {
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "image/webp": {".webp"},
}
OBJECT_KEY_PATTERN = re.compile(
    r"^uploads/\d{4}/\d{2}/\d{2}/[0-9a-f]{32}\.(?:jpg|jpeg|png|webp)$"
)


class OssConfigurationError(RuntimeError):
    pass


class OssValidationError(ValueError):
    pass


class OssService:
    def __init__(self, app_settings: Settings = settings) -> None:
        self.settings = app_settings

    def _bucket(self) -> oss2.Bucket:
        missing = [
            name
            for name, value in (
                ("ALIYUN_OSS_ACCESS_KEY_ID", self.settings.aliyun_oss_access_key_id),
                ("ALIYUN_OSS_ACCESS_KEY_SECRET", self.settings.aliyun_oss_access_key_secret),
                ("ALIYUN_OSS_ENDPOINT", self.settings.aliyun_oss_endpoint),
            )
            if not value
        ]
        if missing:
            raise OssConfigurationError(f"缺少 OSS 环境变量：{', '.join(missing)}")

        auth = oss2.Auth(
            self.settings.aliyun_oss_access_key_id,
            self.settings.aliyun_oss_access_key_secret,
        )
        return oss2.Bucket(
            auth,
            self.settings.aliyun_oss_endpoint,
            self.settings.aliyun_oss_bucket,
        )

    def validate_upload(
        self,
        filename: str,
        content_type: str,
        file_size: int | None = None,
    ) -> str:
        clean_name = filename.strip()
        if (
            not clean_name
            or clean_name != Path(clean_name).name
            or "/" in clean_name
            or "\\" in clean_name
            or "\x00" in clean_name
        ):
            raise OssValidationError("文件名不合法")

        allowed_extensions = ALLOWED_CONTENT_TYPES.get(content_type)
        if not allowed_extensions:
            raise OssValidationError("只允许上传 JPEG、PNG 或 WebP 图片")

        extension = Path(clean_name).suffix.lower()
        if extension not in allowed_extensions:
            raise OssValidationError("文件扩展名与 content_type 不匹配")

        if file_size is not None and file_size > self.settings.max_upload_bytes:
            max_mb = self.settings.max_upload_bytes // (1024 * 1024)
            raise OssValidationError(f"图片大小不能超过 {max_mb}MB")

        return extension

    def create_upload_url(
        self,
        filename: str,
        content_type: str,
        file_size: int | None = None,
    ) -> dict[str, object]:
        extension = self.validate_upload(filename, content_type, file_size)
        now = datetime.now(timezone.utc)
        object_key = (
            f"uploads/{now:%Y/%m/%d}/{uuid4().hex}{extension}"
        )
        headers = {"Content-Type": content_type}
        upload_url = self._bucket().sign_url(
            "PUT",
            object_key,
            self.settings.aliyun_oss_upload_expires,
            headers=headers,
            slash_safe=True,
        )
        return {
            "upload_url": upload_url,
            "object_key": object_key,
            "expires_in": self.settings.aliyun_oss_upload_expires,
            "headers": headers,
        }

    def create_download_url(self, object_key: str) -> str:
        self.validate_object_key(object_key)
        return self._bucket().sign_url(
            "GET",
            object_key,
            self.settings.aliyun_oss_download_expires,
            slash_safe=True,
        )

    @staticmethod
    def validate_object_key(object_key: str) -> None:
        clean_key = object_key.strip()
        posix_path = PurePosixPath(clean_key)
        if (
            not clean_key
            or clean_key.startswith("/")
            or ".." in posix_path.parts
            or not OBJECT_KEY_PATTERN.fullmatch(clean_key)
        ):
            raise OssValidationError("图片 object_key 不合法")


oss_service = OssService()
