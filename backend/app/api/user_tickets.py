import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Ticket
from app.db.session import get_db
from app.tickets.enums import TicketStatus
from app.tickets.schemas import TicketCreate, TicketDetail, TicketRead, TicketUpdate
from app.tickets.service import get_ticket_detail_or_404, get_ticket_or_404, submit_ticket

logger = logging.getLogger("app.api.user_tickets")

router = APIRouter(prefix="/user/tickets", tags=["user tickets"])


@router.post("", response_model=TicketRead, status_code=201)
def create_ticket(payload: TicketCreate, db: Session = Depends(get_db)) -> Ticket:
    ticket = Ticket(**payload.model_dump(), status=TicketStatus.DRAFT)
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    logger.info("用户创建工单草稿: ticket_id=%d customer_id=%s", ticket.id, ticket.customer_id)
    return ticket


@router.get("", response_model=list[TicketRead])
def list_my_tickets(
    customer_id: str | None = None,
    status: TicketStatus | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[Ticket]:
    stmt = select(Ticket).order_by(Ticket.created_at.desc()).limit(limit).offset(offset)
    if customer_id:
        stmt = stmt.where(Ticket.customer_id == customer_id)
    if status:
        stmt = stmt.where(Ticket.status == status)
    tickets = list(db.scalars(stmt))
    logger.info("用户查看工单列表: count=%d customer_id=%s status=%s", len(tickets), customer_id, status)
    return tickets


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_my_ticket(ticket_id: int, db: Session = Depends(get_db)) -> TicketDetail:
    return get_ticket_detail_or_404(db, ticket_id)


@router.patch("/{ticket_id}", response_model=TicketRead)
def update_ticket(ticket_id: int, payload: TicketUpdate, db: Session = Depends(get_db)) -> Ticket:
    ticket = get_ticket_or_404(db, ticket_id)
    if ticket.status not in {TicketStatus.DRAFT, TicketStatus.NEEDS_USER_INFO}:
        raise HTTPException(
            status_code=409,
            detail="Only draft or needs_user_info tickets can be edited by users.",
        )

    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(ticket, key, value)
    if ticket.status == TicketStatus.NEEDS_USER_INFO:
        ticket.status = TicketStatus.DRAFT

    db.commit()
    db.refresh(ticket)
    logger.info("用户修改工单: ticket_id=%d status=%s", ticket_id, ticket.status)
    return ticket


@router.post("/{ticket_id}/submit", response_model=TicketRead)
def submit_my_ticket(ticket_id: int, db: Session = Depends(get_db)) -> Ticket:
    ticket = get_ticket_or_404(db, ticket_id)
    if ticket.status not in {TicketStatus.DRAFT, TicketStatus.NEEDS_USER_INFO}:
        raise HTTPException(status_code=409, detail="Only draft or needs_user_info tickets can be submitted.")

    submit_ticket(ticket)
    db.commit()
    db.refresh(ticket)
    logger.info("用户提交工单: ticket_id=%d customer_id=%s", ticket.id, ticket.customer_id)
    return ticket
