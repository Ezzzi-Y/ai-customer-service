from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Ticket, TicketAIAnalysis, TicketInfoRequest
from app.tickets.enums import InfoRequestSource, TicketStatus
from app.tickets.schemas import TicketDetail


def get_ticket_or_404(db: Session, ticket_id: int) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


def get_ticket_detail_or_404(db: Session, ticket_id: int) -> TicketDetail:
    stmt = (
        select(Ticket)
        .where(Ticket.id == ticket_id)
        .options(
            selectinload(Ticket.analyses),
            selectinload(Ticket.confirmation),
            selectinload(Ticket.info_requests),
        )
    )
    ticket = db.scalar(stmt)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return to_ticket_detail(ticket)


def to_ticket_detail(ticket: Ticket) -> TicketDetail:
    latest_analysis = ticket.analyses[-1] if ticket.analyses else None
    return TicketDetail.model_validate(
        {
            **ticket.__dict__,
            "latest_analysis": latest_analysis,
            "confirmation": ticket.confirmation,
            "info_requests": ticket.info_requests,
        }
    )


def submit_ticket(ticket: Ticket) -> None:
    ticket.status = TicketStatus.SUBMITTED
    ticket.submitted_at = datetime.now(UTC)


def create_info_request(
    db: Session,
    ticket_id: int,
    questions: list[str],
    note: str | None,
    requested_by: InfoRequestSource,
) -> TicketInfoRequest:
    request = TicketInfoRequest(
        ticket_id=ticket_id,
        questions=questions,
        note=note,
        requested_by=requested_by,
    )
    db.add(request)
    return request


def analysis_to_info_request(db: Session, analysis: TicketAIAnalysis) -> TicketInfoRequest | None:
    if not analysis.needs_more_info or not analysis.missing_info_questions:
        return None
    return create_info_request(
        db=db,
        ticket_id=analysis.ticket_id,
        questions=analysis.missing_info_questions,
        note="AI analysis found that more user information is required.",
        requested_by=InfoRequestSource.AI,
    )
