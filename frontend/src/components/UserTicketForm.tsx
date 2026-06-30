import { useState, type FormEvent } from "react";

export default function UserTicketForm() {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [channel, setChannel] = useState("web");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ id?: number; status?: string; error?: string } | null>(null);

  async function createTicket(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setResult(null);
    try {
      const res = await fetch("/api/user/tickets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title,
          content,
          customer_name: customerName || null,
          customer_id: customerId || null,
          channel,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(String(data.detail || res.statusText));
      setResult(data);
    } catch (err) {
      setResult({ error: String(err) });
    } finally {
      setLoading(false);
    }
  }

  async function submitTicket(ticketId: number) {
    setLoading(true);
    setResult(null);
    try {
      const res = await fetch(`/api/user/tickets/${ticketId}/submit`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(String(data.detail || res.statusText));
      setResult(data);
    } catch (err) {
      setResult({ error: String(err) });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="user-form">
      <h2>提交工单</h2>

      <form onSubmit={createTicket}>
        <div className="form-row">
          <label>标题</label>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="简要描述问题"
            required
            minLength={1}
            maxLength={200}
          />
        </div>

        <div className="form-row">
          <label>内容</label>
          <textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="详细描述您的问题，请包含订单号、金额等关键信息"
            rows={5}
            required
          />
        </div>

        <div className="field-grid-2">
          <div className="form-row">
            <label>用户 ID</label>
            <input
              value={customerId}
              onChange={(e) => setCustomerId(e.target.value)}
              placeholder="customer-001"
            />
          </div>
          <div className="form-row">
            <label>用户名</label>
            <input
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              placeholder="张三"
            />
          </div>
        </div>

        <div className="form-row">
          <label>渠道</label>
          <select value={channel} onChange={(e) => setChannel(e.target.value)}>
            <option value="web">网页</option>
            <option value="app">App</option>
            <option value="wechat">微信</option>
            <option value="phone">电话</option>
          </select>
        </div>

        <div className="form-actions">
          <button type="submit" disabled={loading}>
            {loading ? "创建中..." : "创建草稿"}
          </button>
          {result?.id && (
            <button
              type="button"
              disabled={loading}
              onClick={() => submitTicket(result.id!)}
            >
              {loading ? "提交中..." : "提交工单"}
            </button>
          )}
        </div>
      </form>

      {result && (
        <div className={`form-result ${result.error ? "error" : ""}`}>
          <pre>{JSON.stringify(result, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
