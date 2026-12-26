import { useState, useEffect, useCallback, type ElementType } from "react";
import { LayoutDashboard, Mail, ShieldCheck, Activity, X } from "lucide-react";
import DashboardTab from "./components/DashboardTab";
import ChatTab from "./components/ChatTab";
import ApprovalTab from "./components/ApprovalTab";
import OpsAuditTab from "./components/OpsAuditTab";
import { api } from "./api";
import type { Deal } from "./types";

type TabId = "dashboard" | "chat" | "approvals" | "ops";

const TABS: { id: TabId; label: string; icon: ElementType }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "chat", label: "Chat", icon: Activity },
  { id: "approvals", label: "Approvals", icon: Mail },
  { id: "ops", label: "Ops & Audit", icon: ShieldCheck },
];

export default function App() {
  const [tab, setTab] = useState<TabId>("dashboard");
  const [mockMode, setMockMode] = useState<boolean>(true);
  const [pendingCount, setPendingCount] = useState<number>(0);
  const [drawerDeal, setDrawerDeal] = useState<Deal | null>(null);
  const [dashVersion, setDashVersion] = useState(0);

  const refreshHeader = useCallback(async () => {
    try {
      const health = await api.health();
      setMockMode(!!health.mock_mode);
      const stats = await api.stats();
      setPendingCount(stats?.pending_approvals ?? 0);
    } catch {
      // offline — keep the current values
    }
  }, []);

  useEffect(() => {
    refreshHeader();
    const iv = setInterval(refreshHeader, 15000);
    return () => clearInterval(iv);
  }, [refreshHeader]);

  // keep header counters fresh when switching tabs
  useEffect(() => {
    refreshHeader();
  }, [tab, refreshHeader]);

  // Load the full deal (documents, contacts, audit trail) before opening the drawer.
  const openDrawer = useCallback(async (deal: Deal) => {
    try {
      setDrawerDeal(await api.getDeal(deal.id));
    } catch {
      setDrawerDeal(deal);
    }
  }, []);

  const refreshDrawer = useCallback(async () => {
    if (!drawerDeal) return;
    try {
      setDrawerDeal(await api.getDeal(drawerDeal.id));
    } catch {
      // keep showing the current version
    }
  }, [drawerDeal]);

  const closeDrawer = useCallback(() => {
    setDrawerDeal(null);
    setDashVersion((v) => v + 1); // refresh the dashboard behind the drawer
    refreshHeader();
  }, [refreshHeader]);

  useEffect(() => {
    if (!drawerDeal) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeDrawer();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerDeal, closeDrawer]);

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <div className="brand-mark">PE</div>
          <div>
            <div className="brand-text">PE Deal OS</div>
            <div className="brand-sub">One system, six layers</div>
          </div>
        </div>
        <div className="header-right">
          <div className={`mock-badge ${mockMode ? "" : "live"}`}>
            <span className="dot"></span>
            {mockMode ? "Mock mode · zero API keys" : "Live mode · models connected"}
          </div>
          {pendingCount > 0 && (
            <button
              className="pending-pill"
              onClick={() => setTab("approvals")}
              title="Open approval inbox"
            >
              <span className="dot"></span>
              {pendingCount} pending approval{pendingCount === 1 ? "" : "s"}
            </button>
          )}
        </div>
      </header>

      <div className="app-main">
        <nav className="tabs" role="tablist" aria-label="Main navigation">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                role="tab"
                aria-selected={active}
                className={`tab ${active ? "active" : ""}`}
                onClick={() => setTab(t.id)}
              >
                <Icon size={16} /> {t.label}
              </button>
            );
          })}
        </nav>

        <div className="app-body">
          {tab === "dashboard" && (
            <DashboardTab key={dashVersion} openDrawer={openDrawer} onChanged={refreshHeader} />
          )}
          {tab === "chat" && <ChatTab />}
          {tab === "approvals" && <ApprovalTab onChanged={refreshHeader} />}
          {tab === "ops" && <OpsAuditTab onChanged={refreshHeader} />}
        </div>
      </div>

      {drawerDeal && (
        <>
          <div className="drawer-backdrop" onClick={closeDrawer} />
          <aside className="drawer open" role="dialog" aria-label={`Deal detail — ${drawerDeal.company_name}`}>
            <div className="drawer-header">
              <div>
                <div className="drawer-eyebrow">Deal #{drawerDeal.id}</div>
                <div className="drawer-title">{drawerDeal.company_name}</div>
              </div>
              <button className="drawer-close" onClick={closeDrawer} aria-label="Close deal detail">
                <X size={20} />
              </button>
            </div>
            <div className="drawer-body">
              <DashboardTab
                deal={drawerDeal}
                inDrawer={true}
                onRefresh={refreshDrawer}
                onChanged={refreshHeader}
              />
            </div>
          </aside>
        </>
      )}
    </div>
  );
}
