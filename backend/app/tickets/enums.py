from enum import StrEnum


class TicketStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    NEEDS_USER_INFO = "needs_user_info"
    CONFIRMED = "confirmed"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class TicketCategory(StrEnum):
    INVOICE = "invoice"
    PRODUCT_CONSULTATION = "product_consultation"
    LOGISTICS = "logistics"
    ORDER_CHANGE = "order_change"
    COMPLAINT = "complaint"
    AFTER_SALES = "after_sales"
    REFUND = "refund"
    OTHER = "other"


class TicketPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class SupportTeam(StrEnum):
    FINANCE = "finance_team"
    PRODUCT = "product_team"
    LOGISTICS = "logistics_team"
    ORDER_COMPLAINT = "order_complaint_team"
    AFTER_SALES_REFUND = "after_sales_refund_team"


class InfoRequestSource(StrEnum):
    AI = "ai"
    AGENT = "agent"
