from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, model_validator


AllowedImageType = Literal["image/jpeg", "image/png", "image/webp"]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class PresignUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: AllowedImageType
    file_size: int | None = Field(default=None, gt=0)


class PresignUploadResponse(BaseModel):
    upload_url: str
    object_key: str
    expires_in: int
    headers: dict[str, str]


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=20_000)


class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=20_000)
    image_keys: list[str] = Field(default_factory=list, max_length=4)
    image_urls: list[HttpUrl] = Field(default_factory=list, max_length=4)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def require_message_or_image(self) -> "ChatRequest":
        if not self.message.strip() and not self.image_keys and not self.image_urls:
            raise ValueError("message、image_keys 或 image_urls 至少需要提供一项")
        return self


class ChatResponse(BaseModel):
    answer: str
