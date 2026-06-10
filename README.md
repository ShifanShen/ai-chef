# 私人 AI 主厨

这是一个基于现有 LangChain Agent demo 封装的单页 Web 应用。用户可以输入饮食需求，也可以将食材图片通过浏览器直传到阿里云 OSS；后端会为私有图片生成临时访问地址，再交给现有 Agent 识别食材、使用 Tavily 搜索菜谱并生成推荐。
![maki-chef.png](frontend/assets/maki-chef.png)
## 项目结构

```text
backend/
  main.py                 FastAPI 入口
  config.py               环境变量和绝对路径配置
  schemas.py              API 请求/响应模型
  routers/                聊天与 OSS 路由
  services/
    agent_service.py      LangChain Agent Web adapter
    agent_prompt.py       从 notebook 整理的主厨系统提示词
    oss_service.py        OSS PUT/GET 预签名
frontend/
  index.html
  styles.css
  app.js
  assets/maki-chef.png
resources/
  ai_chef.db
```

原有的 `test_api.ipynb` 保持不变。Web 层复用了其中的核心组合：

- `qwen3.5-plus`，通过 DashScope OpenAI-compatible API 调用
- `TavilySearch(max_results=5, topic="general")`
- `SqliteSaver`
- `create_agent`
- LangChain 多模态 `HumanMessage`

## 环境变量

复制示例文件并填写真实配置：

```powershell
Copy-Item .env.example .env
```

必填变量：

| 变量 | 说明 |
| --- | --- |
| `DASHSCOPE_API_KEY` | DashScope API Key |
| `DASHSCOPE_BASE_URL` | OpenAI-compatible 地址 |
| `DASHSCOPE_MODEL` | 默认 `qwen3.5-plus` |
| `TAVILY_API_KEY` | Tavily 搜索 Key |
| `ALIYUN_OSS_ACCESS_KEY_ID` | OSS AccessKey ID，仅后端读取 |
| `ALIYUN_OSS_ACCESS_KEY_SECRET` | OSS AccessKey Secret，仅后端读取 |
| `ALIYUN_OSS_ENDPOINT` | Bucket 所在地域 Endpoint |
| `ALIYUN_OSS_BUCKET` | 默认 `shifanshen-ai-chef` |

可选变量见 [.env.example](./.env.example)。`.env` 已被 Git 忽略，不要将真实密钥提交到仓库。

## 安装依赖

项目当前使用 `uv`：

```powershell
uv sync
```

也可以使用普通虚拟环境：

```powershell
pip install -r requirements.txt
```

## 启动后端

在项目根目录运行：

```powershell
uv run uvicorn backend.main:app --reload
```

打开：

- Web 页面：<http://localhost:8000>
- API 文档：<http://localhost:8000/docs>
- 健康检查：<http://localhost:8000/api/health>

FastAPI 已直接托管 `frontend/`，这是最简单的本地启动方式。

## 单独启动前端

需要前后端分开调试时，先保持后端运行，再执行：

```powershell
python -m http.server 5173 --directory frontend
```

然后访问 <http://localhost:5173>。前端在非 `8000` 端口运行时会请求 `http://localhost:8000`。

## API

### `GET /api/health`

返回：

```json
{"status": "ok"}
```

### `POST /api/oss/presign-upload`

请求：

```json
{
  "filename": "tomato.png",
  "content_type": "image/png",
  "file_size": 204800
}
```

后端校验文件名、扩展名、MIME 和大小，然后返回带签名的 PUT URL、自动生成的 `object_key` 以及必须随 PUT 发送的请求头。

### `POST /api/chat`

请求：

```json
{
  "message": "这些食材可以做什么？",
  "image_keys": ["uploads/2026/06/10/xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.png"],
  "history": [
    {"role": "user", "content": "我想做一个简单晚餐"},
    {"role": "assistant", "content": "可以，我会优先推荐简单家常菜。"}
  ]
}
```

Bucket 不需要公开读。后端会根据 `image_keys` 生成短期 signed GET URL，再构造多模态消息传给 Agent。

### `POST /api/chat/stream`

请求体与 `/api/chat` 相同，响应类型为 `application/x-ndjson`。前端使用 Fetch
ReadableStream 逐行读取事件：

```json
{"type":"delta","content":"番茄"}
{"type":"delta","content":"炒蛋"}
{"type":"done","answer":"番茄炒蛋"}
```

Agent 搜索工具执行期间连接会保持打开，模型开始生成后页面会逐段显示回复。

## OSS Bucket CORS

浏览器会直接 PUT 到 OSS，因此 Bucket 必须配置 CORS。开发环境建议：

```text
AllowedOrigin:
- http://localhost:5173
- http://localhost:8000

AllowedMethod:
- PUT
- GET
- POST
- OPTIONS

AllowedHeader:
- *

ExposeHeader:
- ETag
```

实际部署时请将 `AllowedOrigin` 收紧为真实前端域名。

## Agent 接入说明

当前 adapter 位于 `backend/services/agent_service.py`，公开函数为：

```python
async def run_ai_chef_agent(
    message: str,
    image_urls: list[str] | None = None,
    history: list[dict] | None = None,
) -> str:
    ...
```

Agent 是同步执行的，因此 adapter 使用 `asyncio.to_thread` 避免直接阻塞 FastAPI 事件循环。初始化采用懒加载，缺少模型或 Tavily 配置时健康检查仍可使用，聊天接口会返回明确的 `503`。

## 测试

```powershell
uv run python -m unittest discover -v
```

## 常见问题

### `sqlite3.OperationalError: unable to open database file`

配置会把 `AI_CHEF_DB_PATH` 相对路径解析到项目根目录，并自动创建数据库父目录。默认绝对位置最终为 `项目根目录/resources/ai_chef.db`。确认当前用户对项目目录有写权限。

### OSS PUT 返回 403

检查以下内容：

- `ALIYUN_OSS_ENDPOINT` 是否与 Bucket 地域一致
- AccessKey 是否有目标 Bucket 的 `PutObject` 权限
- 前端 PUT 时的 `Content-Type` 是否与签名请求完全一致
- signed URL 是否已超过 `ALIYUN_OSS_UPLOAD_EXPIRES`
- 本机时间是否准确

### 浏览器提示 CORS

分别检查 FastAPI 的 `CORS_ORIGINS` 和 OSS Bucket CORS。图片上传请求实际发往 OSS，仅配置 FastAPI CORS 不够。

### 聊天接口返回 503

查看响应中的缺失变量提示，确认 DashScope、Tavily 和 OSS 环境变量已经写入 `.env`，然后重启后端。

### 图片上传成功但 Agent 无法读取

确认 AccessKey 具备 `GetObject` 权限，且 `ALIYUN_OSS_DOWNLOAD_EXPIRES` 足够覆盖一次模型调用。Bucket 可以继续保持私有读。
