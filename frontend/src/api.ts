const BASE = "/api";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json();
}

export interface Ticket {
  id: number;
  title: string;
  content: string;
  customer_name: string | null;
  customer_id: string | null;
  channel: string;
  status: string;
  created_at: string;
  updated_at: string;
  submitted_at: string | null;
}

export interface TicketDetail extends Ticket {
  latest_analysis: Analysis | null;
  confirmation: Confirmation | null;
  info_requests: InfoRequest[];
}

export interface Analysis {
  id: number;
  ticket_id: number;
  category: string;
  priority: string;
  summary: string;
  confidence: number;
  evidence: string[];
  suggested_team: string;
  suggested_assignee_role: string | null;
  is_business_related: boolean;
  is_auto_processable: boolean;
  auto_process_suggestion: string | null;
  needs_more_info: boolean;
  missing_info_questions: string[];
  needs_human_review: boolean;
  risk_notes: string[];
  handling_opinion: string | null;
  model_name: string | null;
  raw_output: Record<string, unknown> | null;
  created_at: string;
}

export interface Confirmation {
  id: number;
  ticket_id: number;
  final_category: string;
  final_priority: string;
  final_team: string;
  handling_opinion: string;
  manual_note: string | null;
  confirmed_at: string;
}

export interface InfoRequest {
  id: number;
  ticket_id: number;
  questions: string[];
  note: string | null;
  requested_by: string;
  created_at: string;
  resolved_at: string | null;
}

// Agent API
export function listAgentTickets(params?: {
  status?: string;
  limit?: number;
  offset?: number;
}) {
  const search = new URLSearchParams();
  if (params?.status) search.set("status", params.status);
  if (params?.limit) search.set("limit", String(params.limit));
  if (params?.offset) search.set("offset", String(params.offset));
  const qs = search.toString();
  return request<TicketDetail[]>(`/agent/tickets${qs ? `?${qs}` : ""}`);
}

export function getAgentTicket(ticketId: number) {
  return request<TicketDetail>(`/agent/tickets/${ticketId}`);
}

export function analyzeTicket(ticketId: number) {
  return request<{ ticket: Ticket; analysis: Analysis }>(
    `/agent/tickets/${ticketId}/analyze`,
    { method: "POST" }
  );
}

export function updateTicketStatus(ticketId: number, status: string) {
  return request<Ticket>(`/agent/tickets/${ticketId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
}

export function confirmTicket(
  ticketId: number,
  payload: {
    final_category: string;
    final_priority: string;
    final_team: string;
    handling_opinion: string;
    manual_note?: string;
  }
) {
  return request<TicketDetail>(`/agent/tickets/${ticketId}/confirmation`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function requestUserInfo(
  ticketId: number,
  payload: { questions: string[]; note?: string }
) {
  return request<TicketDetail>(`/agent/tickets/${ticketId}/request-info`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
