import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.agent import LangChainTicketAnalyzer
from app.db.models import Ticket, TicketAIAnalysis, TicketConfirmation
from app.db.session import get_db
from app.tickets.enums import InfoRequestSource, TicketCategory, TicketPriority, TicketStatus
from app.tickets.schemas import (
    AnalyzeResponse,
    TicketConfirmationCreate,
    TicketDetail,
    TicketInfoRequestCreate,
    TicketRead,
    TicketStatusUpdate,
)
from app.tickets.service import (
    create_info_request,
    get_ticket_detail_or_404,
    get_ticket_or_404,
)

logger = logging.getLogger("app.api.agent_tickets")

router = APIRouter(prefix="/agent/tickets", tags=["agent tickets"])


@router.get("", response_model=list[TicketDetail])
def list_tickets(
    status: TicketStatus | None = None,
    category: TicketCategory | None = None,
    priority: TicketPriority | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[TicketDetail]:
    """客服侧查看工单列表。不传筛选参数时返回所有工单。"""
    stmt = select(Ticket).order_by(Ticket.created_at.desc()).limit(limit).offset(offset)
    if status:
        stmt = stmt.where(Ticket.status == status)
    tickets = list(db.scalars(stmt))

    details = [get_ticket_detail_or_404(db, ticket.id) for ticket in tickets]
    if category:
        details = [
            detail
            for detail in details
            if (detail.confirmation and detail.confirmation.final_category == category)
            or (detail.latest_analysis and detail.latest_analysis.category == category)
        ]
    if priority:
        details = [
            detail
            for detail in details
            if (detail.confirmation and detail.confirmation.final_priority == priority)
            or (detail.latest_analysis and detail.latest_analysis.priority == priority)
        ]
    logger.info(
        "客服查看工单列表: count=%d status=%s category=%s priority=%s limit=%d offset=%d",
        len(details),
        status,
        category,
        priority,
        limit,
        offset,
    )
    return details


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: int, db: Session = Depends(get_db)) -> TicketDetail:
    return get_ticket_detail_or_404(db, ticket_id)


@router.post("/{ticket_id}/analyze", response_model=AnalyzeResponse)
async def analyze_ticket(ticket_id: int, db: Session = Depends(get_db)) -> AnalyzeResponse:
    ticket = get_ticket_or_404(db, ticket_id)
    logger.info("客服触发 AI 分析: ticket_id=%d previous_status=%s", ticket_id, ticket.status)
    previous_status = ticket.status

    try:
        analyzer = LangChainTicketAnalyzer()
        await analyzer.analyze_streaming(ticket_id=ticket.id)
    except Exception as exc:
        db.expire_all()
        ticket = get_ticket_or_404(db, ticket_id)
        ticket.status = previous_status
        db.commit()
        logger.exception("AI 分析失败: ticket_id=%d", ticket_id)
        raise HTTPException(status_code=502, detail=f"AI analysis failed: {exc}") from exc

    db.expire_all()
    detail = get_ticket_detail_or_404(db, ticket_id)
    if detail.latest_analysis is None:
        raise HTTPException(status_code=502, detail="AI analysis did not save a result.")
    logger.info(
        "AI 分析结果已保存: ticket_id=%d analysis_id=%d status=%s category=%s",
        detail.id,
        detail.latest_analysis.id,
        detail.status,
        detail.latest_analysis.category,
    )
    return AnalyzeResponse(ticket=detail, analysis=detail.latest_analysis)


@router.post("/{ticket_id}/request-info", response_model=TicketDetail)
def request_user_info(
    ticket_id: int, payload: TicketInfoRequestCreate, db: Session = Depends(get_db)
) -> TicketDetail:
    ticket = get_ticket_or_404(db, ticket_id)
    logger.info("客服要求补充信息: ticket_id=%d question_count=%d", ticket_id, len(payload.questions))
    create_info_request(
        db=db,
        ticket_id=ticket.id,
        questions=payload.questions,
        note=payload.note,
        requested_by=InfoRequestSource.AGENT,
    )
    ticket.status = TicketStatus.NEEDS_USER_INFO
    db.commit()
    return get_ticket_detail_or_404(db, ticket_id)


@router.patch("/{ticket_id}/confirmation", response_model=TicketDetail)
def confirm_ticket(
    ticket_id: int, payload: TicketConfirmationCreate, db: Session = Depends(get_db)
) -> TicketDetail:
    """人工确认工单，给出最终处理意见。

    人工可以：
    - 直接确认 AI 给出的处理建议
    - 修改 AI 的处理建议
    - 完全自己撰写处理意见
    """
    ticket = get_ticket_or_404(db, ticket_id)

    logger.info(
        "客服确认工单: ticket_id=%d final_category=%s final_team=%s",
        ticket_id,
        payload.final_category,
        payload.final_team,
    )
    confirmation = ticket.confirmation
    if confirmation is None:
        confirmation = TicketConfirmation(ticket_id=ticket.id, **payload.model_dump())
        db.add(confirmation)
    else:
        for key, value in payload.model_dump().items():
            setattr(confirmation, key, value)

    ticket.status = TicketStatus.CONFIRMED
    db.commit()
    return get_ticket_detail_or_404(db, ticket_id)


@router.patch("/{ticket_id}/status", response_model=TicketRead)
def update_ticket_status(
    ticket_id: int, payload: TicketStatusUpdate, db: Session = Depends(get_db)
) -> Ticket:
    ticket = get_ticket_or_404(db, ticket_id)

    # 仅允许关闭工单、要求补充信息时可以跳过置信度检查。
    # 其他状态变更必须置信度 > 0.85 才允许 Agent 自行处理。
    if payload.status not in (TicketStatus.CLOSED, TicketStatus.NEEDS_USER_INFO):
        latest_analysis = (
            db.query(TicketAIAnalysis)
            .filter(TicketAIAnalysis.ticket_id == ticket_id)
            .order_by(TicketAIAnalysis.created_at.desc())
            .first()
        )
        if latest_analysis is None or latest_analysis.confidence <= 0.85:
            raise HTTPException(
                status_code=409,
                detail=(
                    "不允许自行修改状态：当前置信度不足（需 > 0.85），"
                    "仅允许关闭工单或要求补充信息。"
                ),
            )

    logger.info("客服更新工单状态: ticket_id=%d from=%s to=%s", ticket_id, ticket.status, payload.status)
    ticket.status = payload.status
    db.commit()
    db.refresh(ticket)
    return ticket
