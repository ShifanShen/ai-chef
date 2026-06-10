from fastapi import APIRouter, HTTPException, status

from backend.schemas import PresignUploadRequest, PresignUploadResponse
from backend.services.oss_service import (
    OssConfigurationError,
    OssValidationError,
    oss_service,
)


router = APIRouter(prefix="/api/oss", tags=["oss"])


@router.post("/presign-upload", response_model=PresignUploadResponse)
def presign_upload(payload: PresignUploadRequest) -> PresignUploadResponse:
    try:
        result = oss_service.create_upload_url(
            filename=payload.filename,
            content_type=payload.content_type,
            file_size=payload.file_size,
        )
        return PresignUploadResponse.model_validate(result)
    except OssValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except OssConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="生成 OSS 上传签名失败",
        ) from exc
