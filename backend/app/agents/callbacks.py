import json
import logging
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

logger = logging.getLogger("app.agents.trace")


def _summarize_content(content: Any, limit: int = 500) -> str:
    text = str(content)
    if len(text) <= limit:
        return text
    return text[:limit] + f"... (共 {len(text)} 字符)"


class TraceCallbackHandler(BaseCallbackHandler):
    """Record LLM and tool calls without logging full ticket content."""

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list],
        **kwargs: Any,
    ) -> None:
        model = serialized.get("kwargs", {}).get("model_name", "unknown")
        logger.info("LLM 调用开始: model=%s", model)
        for index, message_list in enumerate(messages):
            for message in message_list:
                role = getattr(message, "type", "unknown")
                content = getattr(message, "content", "")
                logger.debug("LLM 输入 [%d] role=%s: %s", index, role, _summarize_content(content))

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        for generation_list in response.generations:
            for generation in generation_list:
                message = generation.message
                content = getattr(message, "content", "")
                tool_calls = getattr(message, "tool_calls", [])
                logger.debug("LLM 回复: %s", _summarize_content(content) if content else "(无文本内容)")
                for tool_call in tool_calls:
                    logger.info(
                        "LLM 工具调用请求: name=%s args=%s",
                        tool_call["name"],
                        json.dumps(tool_call["args"], ensure_ascii=False, default=str)[:300],
                    )

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        **kwargs: Any,
    ) -> None:
        name = serialized.get("name", "unknown")
        logger.info("工具执行开始: name=%s", name)
        logger.debug("工具输入: %s", _summarize_content(input_str, 300))

    def on_tool_end(self, output: str, **kwargs: Any) -> None:
        logger.info("工具执行结束")
        logger.debug("工具输出: %s", _summarize_content(output, 500))

    def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        logger.error("工具执行出错: %s", error)

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        logger.error("LLM 调用出错: %s", error)
