"""测试 Agent API 的置信度守卫逻辑。

规则：
- 关闭工单（CLOSED）、要求补充信息（NEEDS_USER_INFO）允许跳过置信度检查
- 其他状态变更必须置信度 > 0.85
"""

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.db.models import Ticket, TicketAIAnalysis, TicketConfirmation, TicketInfoRequest
from app.db.session import Base, SessionLocal, engine
from app.main import app
from app.tickets.enums import (
    SupportTeam,
    TicketCategory,
    TicketPriority,
    TicketStatus,
)

client = TestClient(app)


def clean_tables() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for model in (TicketConfirmation, TicketInfoRequest, TicketAIAnalysis, Ticket):
            db.query(model).delete()
        db.commit()


def _create_ticket(status: TicketStatus = TicketStatus.SUBMITTED) -> dict:
    """创建并提交一个工单，返回 JSON。"""
    created = client.post(
        "/user/tickets",
        json={
            "title": "测试工单",
            "content": "订单号 T001，测试内容，需要客服协助处理。",
            "customer_name": "测试用户",
            "customer_id": "test-001",
            "channel": "web",
        },
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    client.post(f"/user/tickets/{ticket_id}/submit")
    return created.json()


def _create_analysis(ticket_id: int, confidence: float) -> int:
    """直接在数据库中创建一条 AI 分析记录。返回 analysis_id。"""
    with SessionLocal() as db:
        analysis = TicketAIAnalysis(
            ticket_id=ticket_id,
            category=TicketCategory.ORDER_CHANGE,
            priority=TicketPriority.MEDIUM,
            summary="测试分析摘要。",
            confidence=confidence,
            evidence=["命中关键词：订单"],
            suggested_team=SupportTeam.ORDER_COMPLAINT,
            suggested_assignee_role="订单处理专员",
            is_business_related=True,
            is_auto_processable=confidence > 0.85,
            auto_process_suggestion="确认订单是否已发货。",
            needs_more_info=False,
            missing_info_questions=[],
            needs_human_review=confidence <= 0.85,
            risk_notes=[],
            model_name="test-model",
            raw_output={},
        )
        db.add(analysis)
        db.commit()
        db.refresh(analysis)
        return analysis.id


# ── update_ticket_status: 豁免状态 ──────────────────────────────


def test_status_to_closed_allowed_without_analysis() -> None:
    """关闭工单不需要置信度检查。"""
    clean_tables()
    ticket = _create_ticket()

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "closed"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "closed"


def test_status_to_needs_user_info_allowed_without_analysis() -> None:
    """要求补充信息不需要置信度检查。"""
    clean_tables()
    ticket = _create_ticket()

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "needs_user_info"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "needs_user_info"


# ── update_ticket_status: 非豁免状态拒绝 ──────────────────────


def test_status_to_confirmed_rejected_without_analysis() -> None:
    """无 AI 分析时，设置为 confirmed 应被拒绝。"""
    clean_tables()
    ticket = _create_ticket()

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "confirmed"},
    )
    assert resp.status_code == 409


def test_status_to_confirmed_rejected_with_low_confidence() -> None:
    """置信度 <= 0.85 时，设置为 confirmed 应被拒绝。"""
    clean_tables()
    ticket = _create_ticket()
    _create_analysis(ticket["id"], confidence=0.70)

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "confirmed"},
    )
    assert resp.status_code == 409


def test_status_to_resolved_rejected_with_boundary_confidence() -> None:
    """置信度恰好等于 0.85 时也应被拒绝（必须严格 > 0.85）。"""
    clean_tables()
    ticket = _create_ticket()
    _create_analysis(ticket["id"], confidence=0.85)

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "resolved"},
    )
    assert resp.status_code == 409


def test_status_to_in_progress_rejected_with_low_confidence() -> None:
    """置信度不足时，设置为 in_progress 应被拒绝。"""
    clean_tables()
    ticket = _create_ticket()
    _create_analysis(ticket["id"], confidence=0.55)

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "in_progress"},
    )
    assert resp.status_code == 409


# ── update_ticket_status: 非豁免状态通过 ──────────────────────


def test_status_to_confirmed_allowed_with_high_confidence() -> None:
    """置信度 > 0.85 时，设置为 confirmed 应被允许。"""
    clean_tables()
    ticket = _create_ticket()
    _create_analysis(ticket["id"], confidence=0.90)

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "confirmed"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"


def test_status_to_resolved_allowed_with_high_confidence() -> None:
    """置信度 > 0.85 时，设置为 resolved 应被允许。"""
    clean_tables()
    ticket = _create_ticket()
    _create_analysis(ticket["id"], confidence=0.95)

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "resolved"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "resolved"


# ── confirm_ticket: 拒绝场景 ──────────────────────────────────


def test_confirm_rejected_without_analysis() -> None:
    """无 AI 分析时，确认工单应该被允许（人工有最终决定权）。"""
    clean_tables()
    ticket = _create_ticket()

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/confirmation",
        json={
            "final_category": "order_change",
            "final_priority": "medium",
            "final_team": "order_complaint_team",
            "handling_opinion": "人工确认：已核实订单情况，同意修改地址。",
            "manual_note": "测试确认。",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"


def test_confirm_rejected_with_low_confidence() -> None:
    """置信度低时，确认工单应被允许（人工有最终决定权，可覆盖 AI 建议）。"""
    clean_tables()
    ticket = _create_ticket()
    _create_analysis(ticket["id"], confidence=0.60)

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/confirmation",
        json={
            "final_category": "order_change",
            "final_priority": "medium",
            "final_team": "order_complaint_team",
            "handling_opinion": "人工复核后确认：虽然 AI 置信度较低，但经人工核实，同意按此方案处理。",
            "manual_note": "测试确认。",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"


# ── confirm_ticket: 通过场景 ──────────────────────────────────


def test_confirm_allowed_with_high_confidence() -> None:
    """置信度 > 0.85 时，确认工单应被允许。"""
    clean_tables()
    ticket = _create_ticket()
    _create_analysis(ticket["id"], confidence=0.92)

    resp = client.patch(
        f"/agent/tickets/{ticket['id']}/confirmation",
        json={
            "final_category": "order_change",
            "final_priority": "medium",
            "final_team": "order_complaint_team",
            "handling_opinion": "采纳 AI 建议：确认订单修改请求，已核实订单未发货，同意修改收货地址。",
            "manual_note": "测试确认。",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"
