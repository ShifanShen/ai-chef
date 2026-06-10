import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from backend.schemas import ChatRequest, ChatResponse
from backend.services.agent_service import (
    AgentConfigurationError,
    ensure_agent_ready,
    run_ai_chef_agent,
    stream_ai_chef_agent,
)
from backend.services.oss_service import (
    OssConfigurationError,
    OssValidationError,
    oss_service,
)


router = APIRouter(prefix="/api", tags=["chat"])


def _signed_image_urls(payload: ChatRequest) -> list[str]:
    image_urls = [
        oss_service.create_download_url(object_key)
        for object_key in payload.image_keys
    ]
    image_urls.extend(str(url) for url in payload.image_urls)
    return image_urls


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest) -> ChatResponse:
    try:
        answer = await run_ai_chef_agent(
            message=payload.message,
            image_urls=_signed_image_urls(payload),
            history=[item.model_dump() for item in payload.history],
        )
        return ChatResponse(answer=answer)
    except OssValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (OssConfigurationError, AgentConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI 主厨暂时没有响应，请稍后重试",
        ) from exc


@router.post("/chat/stream")
async def chat_stream(payload: ChatRequest) -> StreamingResponse:
    try:
        ensure_agent_ready()
        signed_image_urls = _signed_image_urls(payload)
        history = [item.model_dump() for item in payload.history]

        async def events() -> AsyncIterator[str]:
            answer_parts: list[str] = []
            try:
                async for text in stream_ai_chef_agent(
                    message=payload.message,
                    image_urls=signed_image_urls,
                    history=history,
                ):
                    answer_parts.append(text)
                    yield json.dumps(
                        {"type": "delta", "content": text},
                        ensure_ascii=False,
                    ) + "\n"
                yield json.dumps(
                    {"type": "done", "answer": "".join(answer_parts)},
                    ensure_ascii=False,
                ) + "\n"
            except Exception:
                yield json.dumps(
                    {
                        "type": "error",
                        "message": "AI 主厨暂时没有响应，请稍后重试",
                    },
                    ensure_ascii=False,
                ) + "\n"

        return StreamingResponse(
            events(),
            media_type="application/x-ndjson",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
    except OssValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (OssConfigurationError, AgentConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI 主厨暂时没有响应，请稍后重试",
        ) from exc
