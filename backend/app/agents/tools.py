import logging
from collections.abc import Callable
from typing import ContextManager

from langchain_core.tools import tool

from app.agents.ticket_analysis_service import TicketAnalysisService, dumps

logger = logging.getLogger("app.agents.tools")

TicketAnalysisServiceProvider = Callable[[], ContextManager[TicketAnalysisService]]


def build_ticket_analysis_tools(service_provider: TicketAnalysisServiceProvider):
    @tool
    async def read_ticket(ticket_id: int) -> str:
        """读取待分析工单的基础信息。

        Args:
            ticket_id: 工单 ID。

        Returns:
            JSON 字符串，包含 id、title、content、customer_name、customer_id、channel、status。
        """
        logger.info("工具调用: read_ticket(ticket_id=%d)", ticket_id)
        with service_provider() as service:
            return dumps(service.read_ticket(ticket_id))

    @tool
    async def mark_ticket_analyzing(ticket_id: int) -> str:
        """将工单状态标记为 analyzing，表示 Agent 已开始分析。

        Args:
            ticket_id: 工单 ID。

        Returns:
            JSON 字符串，包含 ticket_id、previous_status、status。
        """
        logger.info("工具调用: mark_ticket_analyzing(ticket_id=%d)", ticket_id)
        with service_provider() as service:
            return dumps(service.mark_analyzing(ticket_id))

    @tool
    async def detect_business_scope(ticket_id: int) -> str:
        """判断工单是否属于当前业务受理范围。

        Args:
            ticket_id: 工单 ID。

        Returns:
            JSON 字符串，包含 ticket_id、is_business_related、matched_keywords、suggested_category、reason。
        """
        logger.info("工具调用: detect_business_scope(ticket_id=%d)", ticket_id)
        with service_provider() as service:
            return dumps(service.detect_business_scope(ticket_id))

    @tool
    async def check_content_substance(ticket_id: int) -> str:
        """检测工单内容是否有实质性业务内容。用于识别纯打招呼、无意义字符、测试文本等无实际诉求的工单。

        应在 mark_ticket_analyzing 之前调用。若返回 is_substantial 为 false，
        则应跳过后续分析步骤，直接调用 close_ticket_no_substance 关闭工单。

        Args:
            ticket_id: 工单 ID。

        Returns:
            JSON 字符串，包含 ticket_id、is_substantial、reason、should_close_directly。
        """
        logger.info("工具调用: check_content_substance(ticket_id=%d)", ticket_id)
        with service_provider() as service:
            return dumps(service.detect_substantial_content(ticket_id))

    @tool
    async def close_ticket_no_substance(ticket_id: int, reason: str) -> str:
        """直接关闭无实质性内容的工单。仅在 check_content_substance 返回 should_close_directly=true 时调用。

        调用此工具后，工单状态变为 closed，同时创建分析记录和确认记录。
        调用后无需再调用 save_ticket_analysis。

        Args:
            ticket_id: 工单 ID。
            reason: 关闭原因，使用 check_content_substance 返回的 reason 字段。

        Returns:
            JSON 字符串，包含 ticket_id、analysis_id、status、reason。
        """
        logger.info("工具调用: close_ticket_no_substance(ticket_id=%d, reason=%s)", ticket_id, reason)
        with service_provider() as service:
            return dumps(service.close_ticket_no_substance(ticket_id, reason))

    @tool
    async def classify_ticket(ticket_id: int, is_business_related: bool) -> str:
        """对工单进行业务分类。

        Args:
            ticket_id: 工单 ID。
            is_business_related: detect_business_scope 返回的 is_business_related。

        Returns:
            JSON 字符串，包含 ticket_id、category、matched_keywords、evidence。
        """
        logger.info(
            "工具调用: classify_ticket(ticket_id=%d, is_business_related=%s)",
            ticket_id,
            is_business_related,
        )
        with service_provider() as service:
            return dumps(service.classify_ticket(ticket_id, is_business_related))

    @tool
    async def assign_support_team(ticket_id: int, category: str) -> str:
        """根据工单分类分配建议处理团队和建议角色。

        Args:
            ticket_id: 工单 ID。
            category: classify_ticket 返回的 category。

        Returns:
            JSON 字符串，包含 ticket_id、category、suggested_team、suggested_assignee_role。
        """
        logger.info("工具调用: assign_support_team(ticket_id=%d, category=%s)", ticket_id, category)
        with service_provider() as service:
            return dumps(service.assign_support_team(ticket_id, category))

    @tool
    async def inspect_required_information(ticket_id: int, category: str) -> str:
        """检查工单是否缺少该分类所需的关键信息。

        Args:
            ticket_id: 工单 ID。
            category: classify_ticket 返回的 category。

        Returns:
            JSON 字符串，包含 ticket_id、category、needs_more_info、missing_info_questions、present_information。
        """
        logger.info(
            "工具调用: inspect_required_information(ticket_id=%d, category=%s)",
            ticket_id,
            category,
        )
        with service_provider() as service:
            return dumps(service.inspect_required_information(ticket_id, category))

    @tool
    async def recommend_handling_action(
        ticket_id: int,
        category: str,
        is_business_related: bool,
        needs_more_info: bool,
    ) -> str:
        """生成自动处理建议、人工接管建议和风险提示。

        Args:
            ticket_id: 工单 ID。
            category: classify_ticket 返回的 category。
            is_business_related: detect_business_scope 返回的 is_business_related。
            needs_more_info: inspect_required_information 返回的 needs_more_info。

        Returns:
            JSON 字符串，包含 ticket_id、category、is_auto_processable、auto_process_suggestion、
            needs_human_review、risk_notes。
        """
        logger.info(
            "工具调用: recommend_handling_action(ticket_id=%d, category=%s, business=%s, needs_more_info=%s)",
            ticket_id,
            category,
            is_business_related,
            needs_more_info,
        )
        with service_provider() as service:
            return dumps(
                service.recommend_handling_action(
                    ticket_id=ticket_id,
                    category=category,
                    is_business_related=is_business_related,
                    needs_more_info=needs_more_info,
                )
            )

    @tool
    async def save_ticket_analysis(
        ticket_id: int,
        scope_result: str,
        classification_result: str,
        team_result: str,
        information_result: str,
        handling_result: str,
        auto_process_suggestion: str | None = None,
        handling_opinion: str | None = None,
    ) -> str:
        """保存 AI 分析结果并更新工单状态。

        Args:
            ticket_id: 工单 ID。
            scope_result: detect_business_scope 返回的完整 JSON 字符串。
            classification_result: classify_ticket 返回的完整 JSON 字符串。
            team_result: assign_support_team 返回的完整 JSON 字符串。
            information_result: inspect_required_information 返回的完整 JSON 字符串。
            handling_result: recommend_handling_action 返回的完整 JSON 字符串。
            auto_process_suggestion: 由你根据工单具体内容动态生成的处理建议。需结合分类、用户诉求和工单正文撰写，1-3 句即可。不传则使用默认模板。
            handling_opinion: 你对本工单的完整处理意见。应综合分类、用户诉求、信息完整度和风险情况，给出 2-5 句的自然语言处理意见。这是工单的最终 AI 处理建议。

        Returns:
            JSON 字符串，包含 ticket_id、analysis_id、status、analysis。此工具会直接写入数据库。
        """
        logger.info("工具调用: save_ticket_analysis(ticket_id=%d)", ticket_id)
        with service_provider() as service:
            return dumps(
                service.save_ai_analysis(
                    ticket_id=ticket_id,
                    scope_result=scope_result,
                    classification_result=classification_result,
                    team_result=team_result,
                    information_result=information_result,
                    handling_result=handling_result,
                    auto_process_suggestion=auto_process_suggestion,
                    handling_opinion=handling_opinion,
                )
            )

    return [
        read_ticket,
        mark_ticket_analyzing,
        check_content_substance,
        detect_business_scope,
        classify_ticket,
        assign_support_team,
        inspect_required_information,
        recommend_handling_action,
        save_ticket_analysis,
        close_ticket_no_substance,
    ]
