from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.session import Base
from app.tickets.enums import (
    InfoRequestSource,
    SupportTeam,
    TicketCategory,
    TicketPriority,
    TicketStatus,
)


def json_type() -> JSON:
    return JSON()


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    customer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    customer_id: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    channel: Mapped[str] = mapped_column(String(50), default="web")
    status: Mapped[TicketStatus] = mapped_column(
        SAEnum(TicketStatus, name="ticket_status", values_callable=lambda x: [e.value for e in x]),
        default=TicketStatus.DRAFT,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    analyses: Mapped[list["TicketAIAnalysis"]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan", order_by="TicketAIAnalysis.created_at"
    )
    confirmation: Mapped["TicketConfirmation | None"] = relationship(
        back_populates="ticket", cascade="all, delete-orphan", uselist=False
    )
    info_requests: Mapped[list["TicketInfoRequest"]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan", order_by="TicketInfoRequest.created_at"
    )


class TicketAIAnalysis(Base):
    __tablename__ = "ticket_ai_analyses"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    category: Mapped[TicketCategory] = mapped_column(
        SAEnum(TicketCategory, name="ticket_category", values_callable=lambda x: [e.value for e in x])
    )
    priority: Mapped[TicketPriority] = mapped_column(
        SAEnum(TicketPriority, name="ticket_priority", values_callable=lambda x: [e.value for e in x])
    )
    summary: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    evidence: Mapped[list[str]] = mapped_column(json_type())
    suggested_team: Mapped[SupportTeam] = mapped_column(
        SAEnum(SupportTeam, name="support_team", values_callable=lambda x: [e.value for e in x])
    )
    suggested_assignee_role: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_business_related: Mapped[bool]
    is_auto_processable: Mapped[bool]
    auto_process_suggestion: Mapped[str | None] = mapped_column(Text, nullable=True)
    needs_more_info: Mapped[bool]
    missing_info_questions: Mapped[list[str]] = mapped_column(json_type(), default=list)
    needs_human_review: Mapped[bool]
    risk_notes: Mapped[list[str]] = mapped_column(json_type(), default=list)
    handling_opinion: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    raw_output: Mapped[dict[str, Any] | None] = mapped_column(json_type(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ticket: Mapped[Ticket] = relationship(back_populates="analyses")


class TicketConfirmation(Base):
    __tablename__ = "ticket_confirmations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), unique=True, index=True
    )
    final_category: Mapped[TicketCategory] = mapped_column(
        SAEnum(TicketCategory, name="ticket_category", values_callable=lambda x: [e.value for e in x])
    )
    final_priority: Mapped[TicketPriority] = mapped_column(
        SAEnum(TicketPriority, name="ticket_priority", values_callable=lambda x: [e.value for e in x])
    )
    final_team: Mapped[SupportTeam] = mapped_column(
        SAEnum(SupportTeam, name="support_team", values_callable=lambda x: [e.value for e in x])
    )
    handling_opinion: Mapped[str] = mapped_column(Text)
    manual_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ticket: Mapped[Ticket] = relationship(back_populates="confirmation")


class TicketInfoRequest(Base):
    __tablename__ = "ticket_info_requests"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    questions: Mapped[list[str]] = mapped_column(json_type())
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[InfoRequestSource] = mapped_column(
        SAEnum(InfoRequestSource, name="info_request_source", values_callable=lambda x: [e.value for e in x])
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    ticket: Mapped[Ticket] = relationship(back_populates="info_requests")
