from __future__ import annotations

import asyncio
import sqlite3
from threading import Event, Lock, Thread
from typing import Any, AsyncIterator
from uuid import uuid4

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.messages import AIMessage, AIMessageChunk, HumanMessage
from langchain_tavily import TavilySearch
from langgraph.checkpoint.sqlite import SqliteSaver

from backend.config import settings
from backend.services.agent_prompt import SYSTEM_PROMPT


class AgentConfigurationError(RuntimeError):
    pass


_agent: Any | None = None
_agent_init_lock = Lock()
_agent_invoke_lock = Lock()
_connection: sqlite3.Connection | None = None


def _build_agent() -> Any:
    global _agent, _connection

    if _agent is not None:
        return _agent

    with _agent_init_lock:
        if _agent is not None:
            return _agent

        missing = [
            name
            for name, value in (
                ("DASHSCOPE_API_KEY", settings.dashscope_api_key),
                ("DASHSCOPE_BASE_URL", settings.dashscope_base_url),
                ("TAVILY_API_KEY", settings.tavily_api_key),
            )
            if not value
        ]
        if missing:
            raise AgentConfigurationError(
                f"缺少 Agent 环境变量：{', '.join(missing)}"
            )

        model = init_chat_model(
            model=settings.dashscope_model,
            model_provider="openai",
            api_key=settings.dashscope_api_key,
            base_url=settings.dashscope_base_url,
        )
        web_search = TavilySearch(
            api_key=settings.tavily_api_key,
            max_results=5,
            topic="general",
        )

        settings.resources_dir.mkdir(parents=True, exist_ok=True)
        _connection = sqlite3.connect(
            str(settings.database_path),
            check_same_thread=False,
        )
        checkpointer = SqliteSaver(_connection)
        checkpointer.setup()

        _agent = create_agent(
            model=model,
            tools=[web_search],
            system_prompt=SYSTEM_PROMPT,
            checkpointer=checkpointer,
        )
        return _agent


def ensure_agent_ready() -> None:
    _build_agent()


def _history_messages(history: list[dict[str, str]]) -> list[HumanMessage | AIMessage]:
    messages: list[HumanMessage | AIMessage] = []
    for item in history:
        content = item["content"].strip()
        if item["role"] == "user":
            messages.append(HumanMessage(content=content))
        else:
            messages.append(AIMessage(content=content))
    return messages


def _final_user_message(message: str, image_urls: list[str]) -> HumanMessage:
    text = message.strip() or "请识别这些食材，并推荐适合制作的菜。"
    if not image_urls:
        return HumanMessage(content=text)

    content: list[dict[str, str]] = [{"type": "text", "text": text}]
    content.extend({"type": "image", "url": url} for url in image_urls)
    return HumanMessage(content=content)


def _extract_answer(response: dict[str, Any]) -> str:
    for message in reversed(response.get("messages", [])):
        if not isinstance(message, AIMessage):
            continue
        content = message.content
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            text_parts = [
                item.get("text", "")
                for item in content
                if isinstance(item, dict) and item.get("type") == "text"
            ]
            answer = "\n".join(part for part in text_parts if part).strip()
            if answer:
                return answer
    raise RuntimeError("Agent 未返回可展示的文本结果")


def _chunk_text(message: Any) -> str:
    if not isinstance(message, AIMessageChunk):
        return ""

    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            item.get("text", "")
            for item in content
            if isinstance(item, dict) and item.get("type") == "text"
        )
    return ""


def _agent_input(
    message: str,
    image_urls: list[str],
    history: list[dict[str, str]],
) -> tuple[dict[str, list[HumanMessage | AIMessage]], dict[str, Any]]:
    messages = _history_messages(history)
    messages.append(_final_user_message(message, image_urls))
    config = {"configurable": {"thread_id": f"web-{uuid4().hex}"}}
    return {"messages": messages}, config


def _invoke_agent(
    message: str,
    image_urls: list[str],
    history: list[dict[str, str]],
) -> str:
    agent = _build_agent()
    agent_input, config = _agent_input(message, image_urls, history)

    with _agent_invoke_lock:
        response = agent.invoke(agent_input, config)
    return _extract_answer(response)


async def run_ai_chef_agent(
    message: str,
    image_urls: list[str] | None = None,
    history: list[dict[str, str]] | None = None,
) -> str:
    return await asyncio.to_thread(
        _invoke_agent,
        message,
        image_urls or [],
        history or [],
    )


async def stream_ai_chef_agent(
    message: str,
    image_urls: list[str] | None = None,
    history: list[dict[str, str]] | None = None,
) -> AsyncIterator[str]:
    agent = _build_agent()
    agent_input, config = _agent_input(
        message,
        image_urls or [],
        history or [],
    )
    queue: asyncio.Queue[tuple[str, str | Exception | None]] = asyncio.Queue()
    loop = asyncio.get_running_loop()
    stopped = Event()

    def publish(kind: str, value: str | Exception | None = None) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, (kind, value))

    def produce() -> None:
        try:
            with _agent_invoke_lock:
                for item in agent.stream(
                    agent_input,
                    config,
                    stream_mode="messages",
                ):
                    if stopped.is_set():
                        break
                    streamed_message = item[0] if isinstance(item, tuple) else item
                    text = _chunk_text(streamed_message)
                    if text:
                        publish("delta", text)
        except Exception as exc:
            publish("error", exc)
        finally:
            publish("done")

    Thread(target=produce, name="ai-chef-stream", daemon=True).start()

    try:
        while True:
            kind, value = await queue.get()
            if kind == "delta":
                yield str(value)
            elif kind == "error":
                if isinstance(value, Exception):
                    raise value
                raise RuntimeError("Agent 流式输出失败")
            else:
                break
    finally:
        stopped.set()
