from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.routers.chat import router as chat_router
from backend.routers.oss import router as oss_router
from backend.schemas import HealthResponse


app = FastAPI(
    title="私人 AI 主厨 API",
    version="0.1.0",
    description="复用 LangChain Agent demo 的食材识别与菜谱推荐服务。",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(oss_router)
app.include_router(chat_router)


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    return HealthResponse()


if settings.frontend_dir.exists():
    app.mount(
        "/",
        StaticFiles(directory=settings.frontend_dir, html=True),
        name="frontend",
    )
