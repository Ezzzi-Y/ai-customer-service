import json
import logging
import time
from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.callbacks import TraceCallbackHandler
from app.agents.prompt_loader import load_prompt
from app.agents.ticket_analysis_service import create_ticket_analysis_service_context
from app.agents.tools import build_ticket_analysis_tools
from app.core.config import get_settings
from app.core.logging import mask_secret

logger = logging.getLogger("app.agents")


USER_PROMPT_TEMPLATE = """请分析工单 ID：{ticket_id}

请严格按照系统提示词中的工具工作流完成分析，并通过 save_ticket_analysis 保存结果。
"""


def _content_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return str(content)


def _tool_preview(value: Any, limit: int = 800) -> str:
    text = _content_text(value)
    if len(text) <= limit:
        return text
    return text[:limit] + f"... (共 {len(text)} 字符)"


def _latest_message_content(output: Any) -> str:
    if not isinstance(output, dict):
        return ""
    messages = output.get("messages")
    if not messages:
        return ""
    return _content_text(getattr(messages[-1], "content", ""))


def _tool_output_content(output: Any) -> str:
    return _content_text(getattr(output, "content", output))


def _usage_from_message(message: Any) -> dict[str, Any]:
    usage: dict[str, Any] = {}

    usage_metadata = getattr(message, "usage_metadata", None)
    if isinstance(usage_metadata, dict):
        usage.update(usage_metadata)

    response_metadata = getattr(message, "response_metadata", None)
    if isinstance(response_metadata, dict):
        token_usage = response_metadata.get("token_usage")
        if isinstance(token_usage, dict):
            usage.update(token_usage)
        for key in ("model_name", "finish_reason", "system_fingerprint"):
            if key in response_metadata:
                usage[key] = response_metadata[key]

    return usage


def _usage_from_event_data(data: dict[str, Any]) -> dict[str, Any]:
    output = data.get("output")
    if output is not None:
        usage = _usage_from_message(output)
        if usage:
            return usage

    response = data.get("response")
    generations = getattr(response, "generations", None)
    if generations:
        usage: dict[str, Any] = {}
        for generation_list in generations:
            for generation in generation_list:
                message = getattr(generation, "message", None)
                usage.update(_usage_from_message(message))
        if usage:
            return usage

    return {}


def build_llm() -> BaseChatModel:
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required for real LangChain analysis.")

    logger.info(
        "构建 LLM: model=%s base_url=%s api_key=%s",
        settings.openai_model,
        settings.openai_base_url or "default",
        mask_secret(settings.openai_api_key),
    )
    return ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
        temperature=settings.openai_temperature,
    )


def build_agent():
    settings = get_settings()
    tools = build_ticket_analysis_tools(lambda: create_ticket_analysis_service_context(settings.openai_model))
    logger.info("构建工单分析 Agent: tools=%s", [agent_tool.name for agent_tool in tools])
    return create_agent(
        model=build_llm(),
        tools=tools,
        system_prompt=load_prompt("system"),
        name="ticket-analysis-agent",
        checkpointer=InMemorySaver(),
    )


class LangChainTicketAnalyzer:
    def __init__(self) -> None:
        settings = get_settings()
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for real LangChain analysis.")

        self.model_name = settings.openai_model
        self.agent = build_agent()

    async def analyze_streaming(
        self,
        *,
        ticket_id: int,
    ) -> dict[str, Any]:
        logger.info("开始流式分析工单: ticket_id=%d", ticket_id)
        user_prompt = USER_PROMPT_TEMPLATE.format(ticket_id=ticket_id)
        thread_id = f"ticket-analysis-{ticket_id}"
        reply_parts: list[str] = []
        final_content = ""
        tool_names: list[str] = []
        saved_result: dict[str, Any] | None = None
        usage: dict[str, Any] = {}
        started_at = time.perf_counter()

        async for event in self.agent.astream_events(
            {"messages": [HumanMessage(content=user_prompt)]},
            config={
                "configurable": {"thread_id": thread_id},
                "callbacks": [TraceCallbackHandler()],
            },
            version="v2",
        ):
            event_name = event.get("event")
            data = event.get("data") or {}
            event_usage = _usage_from_event_data(data)
            if event_usage:
                usage.update(event_usage)

            if event_name == "on_chat_model_stream":
                chunk = data.get("chunk")
                text = _content_text(getattr(chunk, "content", ""))
                if text:
                    reply_parts.append(text)

            elif event_name == "on_tool_start":
                name = event.get("name", "unknown")
                tool_names.append(name)

            elif event_name == "on_tool_end":
                name = event.get("name", "unknown")
                if name == "save_ticket_analysis":
                    output_text = _tool_output_content(data.get("output"))
                    try:
                        saved_payload = json.loads(output_text)
                    except json.JSONDecodeError:
                        logger.warning("save_ticket_analysis 返回非 JSON: preview=%s", output_text[:300])
                    else:
                        if isinstance(saved_payload, dict):
                            saved_result = saved_payload
                elif name == "close_ticket_no_substance":
                    output_text = _tool_output_content(data.get("output"))
                    try:
                        saved_payload = json.loads(output_text)
                    except json.JSONDecodeError:
                        logger.warning("close_ticket_no_substance 返回非 JSON: preview=%s", output_text[:300])
                    else:
                        if isinstance(saved_payload, dict):
                            saved_result = saved_payload

            elif event_name == "on_tool_error":
                logger.error(
                    "Agent 流式事件: tool_error name=%s message=%s",
                    event.get("name", "unknown"),
                    _tool_preview(data.get("error", "工具调用失败"), 500),
                )

            elif event_name == "on_chain_end":
                candidate = _latest_message_content(data.get("output"))
                if candidate:
                    final_content = candidate

        duration_ms = round((time.perf_counter() - started_at) * 1000)
        logger.info(
            "流式工单分析完成: ticket_id=%d saved=%s reply_len=%d tools=%s usage=%s duration_ms=%d",
            ticket_id,
            bool(saved_result),
            len("".join(reply_parts).strip() or final_content.strip()),
            tool_names,
            usage,
            duration_ms,
        )
        if saved_result is None:
            raise RuntimeError("Agent did not call save_ticket_analysis or close_ticket_no_substance successfully.")
        return saved_result
