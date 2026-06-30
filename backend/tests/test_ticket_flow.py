from fastapi.testclient import TestClient

from app.db.models import Ticket, TicketAIAnalysis, TicketConfirmation, TicketInfoRequest
from app.db.session import Base, SessionLocal, engine
from app.main import app


client = TestClient(app)


def clean_tables() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for model in (TicketConfirmation, TicketInfoRequest, TicketAIAnalysis, Ticket):
            db.query(model).delete()
        db.commit()


def test_user_agent_ticket_flow_without_analysis() -> None:
    clean_tables()

    created = client.post(
        "/user/tickets",
        json={
            "title": "需要修改订单地址",
            "content": "订单号 A10002，需要把收货地址改到上海市。",
            "customer_name": "李四",
            "customer_id": "customer-002",
            "channel": "web",
        },
    )
    assert created.status_code == 201
    ticket = created.json()
    assert ticket["status"] == "draft"

    submitted = client.post(f"/user/tickets/{ticket['id']}/submit")
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "submitted"

    listed = client.get("/agent/tickets", params={"status": "submitted"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    updated = client.patch(
        f"/agent/tickets/{ticket['id']}/status",
        json={"status": "needs_user_info"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "needs_user_info"

    edited = client.patch(
        f"/user/tickets/{ticket['id']}",
        json={"content": "订单号 A10002，需要把收货地址改到上海市浦东新区，订单还未发货。"},
    )
    assert edited.status_code == 200
    assert edited.json()["status"] == "draft"


def test_real_langchain_analysis_and_confirmation() -> None:
    clean_tables()

    created = client.post(
        "/user/tickets",
        json={
            "title": "申请退款",
            "content": "订单号 A10003，收到的商品破损，金额 199 元，希望退款。",
            "customer_name": "王五",
            "customer_id": "customer-003",
            "channel": "web",
        },
    ).json()
    client.post(f"/user/tickets/{created['id']}/submit")

    analyzed = client.post(f"/agent/tickets/{created['id']}/analyze")
    assert analyzed.status_code == 200
    body = analyzed.json()
    analysis = body["analysis"]
    assert analysis["category"] in {
        "invoice",
        "product_consultation",
        "logistics",
        "order_change",
        "complaint",
        "after_sales",
        "refund",
        "other",
    }
    assert analysis["suggested_team"] in {
        "finance_team",
        "product_team",
        "logistics_team",
        "order_complaint_team",
        "after_sales_refund_team",
    }
    assert 0 <= analysis["confidence"] <= 1
    assert analysis["evidence"]

    confirmed = client.patch(
        f"/agent/tickets/{created['id']}/confirmation",
        json={
            "final_category": analysis["category"],
            "final_priority": analysis["priority"],
            "final_team": analysis["suggested_team"],
            "handling_opinion": "确认 AI 建议：该工单涉及退款申请，已核实订单信息和退款原因，同意退款处理。",
            "manual_note": "确认 AI 建议，MVP 中仅记录工单处理结论。",
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
