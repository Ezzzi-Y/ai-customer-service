import { useState, useCallback } from "react";
import type { TicketDetail } from "./api";
import { getAgentTicket } from "./api";
import TicketList from "./components/TicketList";
import TicketDetailPanel from "./components/TicketDetail";
import UserTicketForm from "./components/UserTicketForm";
import "./App.css";

type Tab = "user" | "agent";

export default function App() {
  const [tab, setTab] = useState<Tab>("agent");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selectedTicket, setSelectedTicket] = useState<TicketDetail | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const handleSelect = useCallback(async (ticket: TicketDetail) => {
    setSelectedId(ticket.id);
    setLoadingDetail(true);
    try {
      const detail = await getAgentTicket(ticket.id);
      setSelectedTicket(detail);
    } catch (e) {
      console.error(e);
      setSelectedTicket(ticket);
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  const handleRefresh = useCallback(async () => {
    setRefreshKey((k) => k + 1);
    if (selectedId) {
      setLoadingDetail(true);
      try {
        const detail = await getAgentTicket(selectedId);
        setSelectedTicket(detail);
      } catch (e) {
        console.error(e);
      } finally {
        setLoadingDetail(false);
      }
    }
  }, [selectedId]);

  return (
    <main className="app-shell">
      <header className="app-header">
        <h1>AI 工单客服工作台</h1>
        <nav className="tab-nav">
          <button
            className={`tab-btn${tab === "user" ? " active" : ""}`}
            onClick={() => setTab("user")}
          >
            用户提交
          </button>
          <button
            className={`tab-btn${tab === "agent" ? " active" : ""}`}
            onClick={() => setTab("agent")}
          >
            客服工作台
          </button>
        </nav>
        <span className="version">v1.0</span>
      </header>

      {tab === "user" && (
        <div className="user-layout">
          <UserTicketForm />
        </div>
      )}

      {tab === "agent" && (
        <div className="workspace">
          <aside className="left-panel">
            <TicketList
              onSelect={handleSelect}
              selectedId={selectedId}
              refreshKey={refreshKey}
            />
          </aside>

          <section className="right-panel">
            {loadingDetail && <div className="loading-detail">加载详情...</div>}
            {!loadingDetail && selectedTicket && (
              <TicketDetailPanel
                ticket={selectedTicket}
                onRefresh={handleRefresh}
              />
            )}
            {!loadingDetail && !selectedTicket && (
              <div className="placeholder">
                <p>选择一个工单查看详情</p>
              </div>
            )}
          </section>
        </div>
      )}
    </main>
  );
}
