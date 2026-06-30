from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.tickets.enums import SupportTeam, TicketCategory, TicketPriority, TicketStatus


class TicketCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1)
    customer_name: str | None = None
    customer_id: str | None = None
    channel: str = "web"


class TicketUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, min_length=1)


class TicketStatusUpdate(BaseModel):
    status: TicketStatus


class TicketAIAnalysisBase(BaseModel):
    category: TicketCategory
    priority: TicketPriority
    summary: str
    confidence: float = Field(ge=0, le=1)
    evidence: list[str]
    suggested_team: SupportTeam
    suggested_assignee_role: str | None = None
    is_business_related: bool
    is_auto_processable: bool
    auto_process_suggestion: str | None = None
    needs_more_info: bool
    missing_info_questions: list[str] = Field(default_factory=list)
    needs_human_review: bool
    risk_notes: list[str] = Field(default_factory=list)
    handling_opinion: str | None = None


class TicketAIAnalysisCreate(TicketAIAnalysisBase):
    model_name: str | None = None
    raw_output: dict | None = None


class TicketAIAnalysisRead(TicketAIAnalysisBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    model_name: str | None
    raw_output: dict | None
    created_at: datetime


class TicketConfirmationCreate(BaseModel):
    final_category: TicketCategory
    final_priority: TicketPriority
    final_team: SupportTeam
    handling_opinion: str = Field(min_length=1)
    manual_note: str | None = None


class TicketConfirmationRead(TicketConfirmationCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    confirmed_at: datetime


class TicketInfoRequestCreate(BaseModel):
    questions: list[str] = Field(min_length=1)
    note: str | None = None


class TicketInfoRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    questions: list[str]
    note: str | None
    requested_by: str
    created_at: datetime
    resolved_at: datetime | None


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    content: str
    customer_name: str | None
    customer_id: str | None
    channel: str
    status: TicketStatus
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None


class TicketDetail(TicketRead):
    latest_analysis: TicketAIAnalysisRead | None = None
    confirmation: TicketConfirmationRead | None = None
    info_requests: list[TicketInfoRequestRead] = Field(default_factory=list)


class AnalyzeResponse(BaseModel):
    ticket: TicketRead
    analysis: TicketAIAnalysisRead
