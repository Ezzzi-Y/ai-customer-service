import { useState, useEffect } from "react";
import type { TicketDetail } from "../api";
import { listAgentTickets } from "../api";

const STATUS_LABELS: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  analyzing: "分析中",
  analyzed: "已分析",
  needs_user_info: "待补信息",
  confirmed: "已确认",
  in_progress: "处理中",
  resolved: "已解决",
  closed: "已关闭",
};

interface Props {
  onSelect: (ticket: TicketDetail) => void;
  selectedId: number | null;
  refreshKey: number;
}

export default function TicketList({ onSelect, selectedId, refreshKey }: Props) {
  const [tickets, setTickets] = useState<TicketDetail[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    listAgentTickets({ status: statusFilter || undefined, limit: 50 })
      .then(setTickets)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [statusFilter, refreshKey]);

  const statusColor = (s: string) => {
    if (s === "closed") return "#999";
    if (s === "confirmed" || s === "resolved") return "#22c55e";
    if (s === "needs_user_info") return "#f59e0b";
    if (s === "analyzing") return "#3b82f6";
    return "#6b7280";
  };

  return (
    <div className="ticket-list">
      <div className="list-header">
        <h2>工单列表</h2>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">全部状态</option>
          {Object.entries(STATUS_LABELS).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
      </div>
      {loading && <div className="loading">加载中...</div>}
      <div className="list-body">
        {tickets.map((t) => (
          <div
            key={t.id}
            className={`ticket-row${t.id === selectedId ? " active" : ""}`}
            onClick={() => onSelect(t)}
          >
            <div className="row-top">
              <span className="row-id">#{t.id}</span>
              <span className="row-status" style={{ color: statusColor(t.status) }}>
                {STATUS_LABELS[t.status] || t.status}
              </span>
            </div>
            <div className="row-title">{t.title}</div>
            <div className="row-meta">
              {t.customer_name || t.customer_id || "匿名"} &middot;{" "}
              {t.created_at?.slice(0, 16).replace("T", " ")}
            </div>
          </div>
        ))}
        {!loading && tickets.length === 0 && (
          <div className="empty">暂无工单</div>
        )}
      </div>
    </div>
  );
}
