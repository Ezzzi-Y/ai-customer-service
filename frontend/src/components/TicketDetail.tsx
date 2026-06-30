import { useState } from "react";
import type { TicketDetail } from "../api";
import { analyzeTicket, updateTicketStatus, confirmTicket, requestUserInfo } from "../api";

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

const CATEGORY_LABELS: Record<string, string> = {
  invoice: "发票/财务",
  product_consultation: "产品咨询",
  logistics: "物流",
  order_change: "订单修改",
  complaint: "投诉",
  after_sales: "售后",
  refund: "退款",
  other: "其他",
};

const PRIORITY_LABELS: Record<string, string> = {
  low: "低",
  medium: "中",
  high: "高",
  urgent: "紧急",
};

const TEAM_LABELS: Record<string, string> = {
  finance_team: "财务团队",
  product_team: "产品团队",
  logistics_team: "物流团队",
  order_complaint_team: "订单投诉团队",
  after_sales_refund_team: "售后退款团队",
};

interface Props {
  ticket: TicketDetail;
  onRefresh: () => void;
}

export default function TicketDetail({ ticket, onRefresh }: Props) {
  const [newStatus, setNewStatus] = useState(ticket.status);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [confirmForm, setConfirmForm] = useState({
    final_category: ticket.latest_analysis?.category || "other",
    final_priority: ticket.latest_analysis?.priority || "medium",
    final_team: ticket.latest_analysis?.suggested_team || "order_complaint_team",
    handling_opinion: ticket.latest_analysis?.handling_opinion || ticket.latest_analysis?.auto_process_suggestion || "",
    manual_note: "",
  });
  const [infoRequest, setInfoRequest] = useState({ questions: "", note: "" });
  const [showConfirm, setShowConfirm] = useState(false);
  const [showInfoReq, setShowInfoReq] = useState(false);
  const [message, setMessage] = useState("");

  const analysis = ticket.latest_analysis;

  const doAction = async (label: string, fn: () => Promise<unknown>) => {
    setActionLoading(label);
    setMessage("");
    try {
      await fn();
      setMessage(`${label} 成功`);
      onRefresh();
    } catch (e: unknown) {
      setMessage(`操作失败: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setActionLoading(null);
    }
  };

  const statusOptions = [
    "draft", "submitted", "analyzing", "analyzed",
    "needs_user_info", "confirmed", "in_progress", "resolved", "closed",
  ];

  return (
    <div className="ticket-detail">
      <h2>工单详情 #{ticket.id}</h2>

      {message && <div className="msg">{message}</div>}

      {/* 基本信息 */}
      <section className="detail-section">
        <h3>基本信息</h3>
        <div className="info-grid">
          <div className="info-item"><label>标题</label><span>{ticket.title}</span></div>
          <div className="info-item"><label>客户</label><span>{ticket.customer_name || ticket.customer_id || "匿名"}</span></div>
          <div className="info-item"><label>渠道</label><span>{ticket.channel}</span></div>
          <div className="info-item">
            <label>状态</label>
            <span className={`status-badge status-${ticket.status}`}>
              {STATUS_LABELS[ticket.status] || ticket.status}
            </span>
          </div>
          <div className="info-item"><label>创建时间</label><span>{ticket.created_at?.slice(0, 19).replace("T", " ")}</span></div>
          <div className="info-item"><label>提交时间</label><span>{ticket.submitted_at?.slice(0, 19).replace("T", " ") || "未提交"}</span></div>
        </div>
        <div className="content-box">
          <label>工单内容</label>
          <p>{ticket.content}</p>
        </div>
      </section>

      {/* AI 分析 */}
      {analysis && (
        <section className="detail-section analysis-section">
          <h3>AI 分析结果</h3>
          <div className="info-grid">
            <div className="info-item"><label>分类</label><span>{CATEGORY_LABELS[analysis.category] || analysis.category}</span></div>
            <div className="info-item"><label>优先级</label><span>{PRIORITY_LABELS[analysis.priority] || analysis.priority}</span></div>
            <div className="info-item"><label>置信度</label>
              <span style={{ color: analysis.confidence >= 0.85 ? "#22c55e" : analysis.confidence < 0.3 ? "#ef4444" : "#f59e0b", fontWeight: 600 }}>
                {(analysis.confidence * 100).toFixed(0)}%
              </span>
            </div>
            <div className="info-item"><label>建议团队</label><span>{TEAM_LABELS[analysis.suggested_team] || analysis.suggested_team}</span></div>
            <div className="info-item"><label>建议角色</label><span>{analysis.suggested_assignee_role || "-"}</span></div>
            <div className="info-item"><label>模型</label><span>{analysis.model_name || "-"}</span></div>
            <div className="info-item"><label>可自动处理</label><span>{analysis.is_auto_processable ? "是" : "否"}</span></div>
            <div className="info-item"><label>需人工复核</label><span>{analysis.needs_human_review ? "是" : "否"}</span></div>
          </div>
          {analysis.risk_notes.length > 0 && (
            <div className="risk-notes">
              <label>风险提示</label>
              {analysis.risk_notes.map((r, i) => <p key={i} className="risk-item">{r}</p>)}
            </div>
          )}
          {analysis.evidence.length > 0 && (
            <div className="evidence">
              <label>判定依据</label>
              <ul>{analysis.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
            </div>
          )}
          {analysis.auto_process_suggestion && (
            <div className="suggestion">
              <label>处理建议</label>
              <p>{analysis.auto_process_suggestion}</p>
            </div>
          )}
          {analysis.handling_opinion && (
            <div className="suggestion" style={{ borderLeft: "3px solid #3b82f6" }}>
              <label>AI 处理意见</label>
              <p>{analysis.handling_opinion}</p>
            </div>
          )}
          <div className="summary-box">
            <label>AI 摘要</label>
            <p>{analysis.summary}</p>
          </div>
        </section>
      )}

      {!analysis && (
        <section className="detail-section">
          <p className="no-analysis">该工单尚未进行 AI 分析</p>
        </section>
      )}

      {/* 客户确认记录 */}
      {ticket.confirmation && (
        <section className="detail-section">
          <h3>确认记录（最终处理意见）</h3>
          <div className="info-grid">
            <div className="info-item"><label>确认分类</label><span>{CATEGORY_LABELS[ticket.confirmation.final_category]}</span></div>
            <div className="info-item"><label>确认优先级</label><span>{PRIORITY_LABELS[ticket.confirmation.final_priority]}</span></div>
            <div className="info-item"><label>确认团队</label><span>{TEAM_LABELS[ticket.confirmation.final_team]}</span></div>
            <div className="info-item"><label>确认时间</label><span>{ticket.confirmation.confirmed_at?.slice(0, 19).replace("T", " ")}</span></div>
          </div>
          <div className="content-box">
            <label>最终处理意见</label>
            <p>{ticket.confirmation.handling_opinion}</p>
          </div>
          {ticket.confirmation.manual_note && (
            <div className="content-box"><label>备注</label><p>{ticket.confirmation.manual_note}</p></div>
          )}
        </section>
      )}

      {/* 补信息请求 */}
      {ticket.info_requests.length > 0 && (
        <section className="detail-section">
          <h3>补信息请求</h3>
          {ticket.info_requests.map((ir) => (
            <div key={ir.id} className="info-req">
              <div className="info-item"><label>发起方</label><span>{ir.requested_by === "ai" ? "AI" : "客服"}</span></div>
              <div className="info-item"><label>时间</label><span>{ir.created_at.slice(0, 19).replace("T", " ")}</span></div>
              <ul>{ir.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
            </div>
          ))}
        </section>
      )}

      {/* 操作区 */}
      <section className="detail-section actions">
        <h3>操作</h3>

        <div className="action-row">
          <label>修改状态</label>
          <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
            {statusOptions.map((s) => (
              <option key={s} value={s}>{STATUS_LABELS[s]}</option>
            ))}
          </select>
          <button
            disabled={actionLoading !== null || newStatus === ticket.status}
            onClick={() => doAction("修改状态", () => updateTicketStatus(ticket.id, newStatus))}
          >
            {actionLoading === "修改状态" ? "..." : "更新状态"}
          </button>
        </div>

        {!analysis && (
          <div className="action-row">
            <button
              disabled={actionLoading !== null}
              onClick={() => doAction("AI 分析", () => analyzeTicket(ticket.id))}
            >
              {actionLoading === "AI 分析" ? "分析中..." : "触发 AI 分析"}
            </button>
          </div>
        )}

        <div className="action-row">
          <button
            className="btn-secondary"
            disabled={actionLoading !== null}
            onClick={() => setShowConfirm(!showConfirm)}
          >
            {showConfirm ? "收起确认表单" : "客服确认"}
          </button>
          <button
            className="btn-secondary"
            disabled={actionLoading !== null}
            onClick={() => setShowInfoReq(!showInfoReq)}
          >
            {showInfoReq ? "收起补信息表单" : "要求补充信息"}
          </button>
        </div>

        {showConfirm && (
          <div className="confirm-form">
            <div className="form-row">
              <label>分类</label>
              <select
                value={confirmForm.final_category}
                onChange={(e) => setConfirmForm({ ...confirmForm, final_category: e.target.value })}
              >
                {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </div>
            <div className="form-row">
              <label>优先级</label>
              <select
                value={confirmForm.final_priority}
                onChange={(e) => setConfirmForm({ ...confirmForm, final_priority: e.target.value })}
              >
                {Object.entries(PRIORITY_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </div>
            <div className="form-row">
              <label>团队</label>
              <select
                value={confirmForm.final_team}
                onChange={(e) => setConfirmForm({ ...confirmForm, final_team: e.target.value })}
              >
                {Object.entries(TEAM_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </div>
            <div className="form-row">
              <label>处理意见</label>
              <textarea
                rows={5}
                value={confirmForm.handling_opinion}
                onChange={(e) => setConfirmForm({ ...confirmForm, handling_opinion: e.target.value })}
                placeholder="请填写最终处理意见..."
              />
              {analysis?.handling_opinion && (
                <button
                  type="button"
                  className="btn-link"
                  onClick={() =>
                    setConfirmForm({
                      ...confirmForm,
                      handling_opinion: analysis.handling_opinion || "",
                    })
                  }
                >
                  采纳 AI 处理意见
                </button>
              )}
            </div>
            <div className="form-row">
              <label>备注</label>
              <textarea
                rows={2}
                value={confirmForm.manual_note}
                onChange={(e) => setConfirmForm({ ...confirmForm, manual_note: e.target.value })}
              />
            </div>
            <button
              disabled={actionLoading !== null || !confirmForm.handling_opinion.trim()}
              onClick={() =>
                doAction("客服确认", () =>
                  confirmTicket(ticket.id, {
                    final_category: confirmForm.final_category,
                    final_priority: confirmForm.final_priority,
                    final_team: confirmForm.final_team,
                    handling_opinion: confirmForm.handling_opinion,
                    manual_note: confirmForm.manual_note || undefined,
                  })
                )
              }
            >
              {actionLoading === "客服确认" ? "..." : "提交确认"}
            </button>
          </div>
        )}

        {showInfoReq && (
          <div className="confirm-form">
            <div className="form-row">
              <label>问题列表（每行一个）</label>
              <textarea
                rows={3}
                value={infoRequest.questions}
                onChange={(e) => setInfoRequest({ ...infoRequest, questions: e.target.value })}
                placeholder="请输入订单号&#10;请提供退款原因"
              />
            </div>
            <div className="form-row">
              <label>备注</label>
              <input
                type="text"
                value={infoRequest.note}
                onChange={(e) => setInfoRequest({ ...infoRequest, note: e.target.value })}
              />
            </div>
            <button
              disabled={actionLoading !== null || !infoRequest.questions.trim()}
              onClick={() =>
                doAction("请求补信息", () =>
                  requestUserInfo(ticket.id, {
                    questions: infoRequest.questions.split("\n").filter(Boolean),
                    note: infoRequest.note || undefined,
                  })
                )
              }
            >
              {actionLoading === "请求补信息" ? "..." : "发送请求"}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
