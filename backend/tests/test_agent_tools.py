import asyncio
import json

from app.agents.ticket_analysis_service import create_ticket_analysis_service_context
from app.agents.tools import build_ticket_analysis_tools
from app.db.models import Ticket, TicketAIAnalysis, TicketConfirmation, TicketInfoRequest
from app.db.session import Base, SessionLocal, engine
from app.tickets.enums import TicketStatus


def _run(coro):
    return asyncio.run(coro)


def clean_tables() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for model in (TicketConfirmation, TicketInfoRequest, TicketAIAnalysis, Ticket):
            db.query(model).delete()
        db.commit()


def test_ticket_analysis_tools_save_database_result() -> None:
    clean_tables()
    with SessionLocal() as db:
        ticket = Ticket(
            title="需要修改订单地址",
            content="订单号 A10002，需要把收货地址改到上海市浦东新区，订单还未发货。",
            customer_name="李四",
            customer_id="customer-002",
            channel="web",
            status=TicketStatus.SUBMITTED,
        )
        db.add(ticket)
        db.commit()
        ticket_id = ticket.id

    tools = {
        agent_tool.name: agent_tool
        for agent_tool in build_ticket_analysis_tools(lambda: create_ticket_analysis_service_context("test-model"))
    }

    _run(tools["read_ticket"].ainvoke({"ticket_id": ticket_id}))
    _run(tools["mark_ticket_analyzing"].ainvoke({"ticket_id": ticket_id}))

    scope_result = _run(tools["detect_business_scope"].ainvoke({"ticket_id": ticket_id}))
    scope = json.loads(scope_result)

    classification_result = _run(
        tools["classify_ticket"].ainvoke(
            {
                "ticket_id": ticket_id,
                "is_business_related": scope["is_business_related"],
            }
        )
    )
    classification = json.loads(classification_result)

    team_result = _run(
        tools["assign_support_team"].ainvoke(
            {
                "ticket_id": ticket_id,
                "category": classification["category"],
            }
        )
    )
    information_result = _run(
        tools["inspect_required_information"].ainvoke(
            {
                "ticket_id": ticket_id,
                "category": classification["category"],
            }
        )
    )
    information = json.loads(information_result)

    handling_result = _run(
        tools["recommend_handling_action"].ainvoke(
            {
                "ticket_id": ticket_id,
                "category": classification["category"],
                "is_business_related": scope["is_business_related"],
                "needs_more_info": information["needs_more_info"],
            }
        )
    )

    saved_result = _run(
        tools["save_ticket_analysis"].ainvoke(
            {
                "ticket_id": ticket_id,
                "scope_result": scope_result,
                "classification_result": classification_result,
                "team_result": team_result,
                "information_result": information_result,
                "handling_result": handling_result,
            }
        )
    )
    saved = json.loads(saved_result)

    with SessionLocal() as db:
        analysis = db.get(TicketAIAnalysis, saved["analysis_id"])
        ticket = db.get(Ticket, ticket_id)

    assert analysis is not None
    assert ticket is not None
    assert analysis.category == "order_change"
    assert analysis.suggested_team == "order_complaint_team"
    assert analysis.model_name == "test-model"
    assert ticket.status == TicketStatus.RESOLVED


# ── 无实质性内容检测 ─────────────────────────────────────────────

def test_content_substance_greeting_only() -> None:
    """纯打招呼内容应被检测为无实质内容。"""
    from app.agents.ticket_analysis_service import detect_content_substance

    result = detect_content_substance("你好", "在吗")
    assert result["is_substantial"] is False
    assert result["should_close_directly"] is True


def test_content_substance_hello_only() -> None:
    """英文打招呼应被检测为无实质内容。"""
    from app.agents.ticket_analysis_service import detect_content_substance

    result = detect_content_substance("hello", "hi there")
    assert result["is_substantial"] is False
    assert result["should_close_directly"] is True


def test_content_substance_meaningless_chars() -> None:
    """无意义字符应被检测为无实质内容。"""
    from app.agents.ticket_analysis_service import detect_content_substance

    result = detect_content_substance("asdf", "qwer zxcv")
    assert result["is_substantial"] is False
    assert result["should_close_directly"] is True


def test_content_substance_too_short() -> None:
    """极短内容且无业务关键词应被检测为无实质内容。"""
    from app.agents.ticket_analysis_service import detect_content_substance

    result = detect_content_substance("?", "。")
    assert result["is_substantial"] is False
    assert result["should_close_directly"] is True


def test_content_substance_only_test() -> None:
    """测试文本应被检测为无实质内容。"""
    from app.agents.ticket_analysis_service import detect_content_substance

    result = detect_content_substance("test", "测试测试123")
    assert result["is_substantial"] is False
    assert result["should_close_directly"] is True


def test_content_substance_valid_business() -> None:
    """有业务内容的工单应通过检测。"""
    from app.agents.ticket_analysis_service import detect_content_substance

    result = detect_content_substance("退款申请", "订单号 A10003，商品破损，金额 199 元，希望退款。")
    assert result["is_substantial"] is True
    assert result["should_close_directly"] is False


def test_content_substance_short_with_business() -> None:
    """短内容但包含业务关键词应通过检测。"""
    from app.agents.ticket_analysis_service import detect_content_substance

    result = detect_content_substance("退款", "订单 A001 退款")
    assert result["is_substantial"] is True
    assert result["should_close_directly"] is False


def test_close_ticket_no_substance_integration() -> None:
    """测试无实质内容工单的直接关闭流程。"""
    clean_tables()
    with SessionLocal() as db:
        ticket = Ticket(
            title="你好",
            content="在吗",
            customer_name="测试用户",
            customer_id="test-010",
            channel="web",
            status=TicketStatus.SUBMITTED,
        )
        db.add(ticket)
        db.commit()
        ticket_id = ticket.id

    tools = {
        agent_tool.name: agent_tool
        for agent_tool in build_ticket_analysis_tools(lambda: create_ticket_analysis_service_context("test-model"))
    }

    # 步骤 1: 检查内容实质性
    substance_result = _run(tools["check_content_substance"].ainvoke({"ticket_id": ticket_id}))
    substance = json.loads(substance_result)
    assert substance["is_substantial"] is False
    assert substance["should_close_directly"] is True

    # 步骤 2: 直接关闭
    close_result = _run(
        tools["close_ticket_no_substance"].ainvoke(
            {"ticket_id": ticket_id, "reason": substance["reason"]}
        )
    )
    closed = json.loads(close_result)
    assert closed["status"] == "closed"
    assert closed["analysis_id"] is not None

    # 步骤 3: 验证数据库状态
    with SessionLocal() as db:
        t = db.get(Ticket, ticket_id)
        assert t is not None
        assert t.status == TicketStatus.CLOSED

        analysis = db.get(TicketAIAnalysis, closed["analysis_id"])
        assert analysis is not None
        assert analysis.category == "other"
        assert analysis.confidence == 0.0
        assert analysis.is_business_related is False
